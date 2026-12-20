"""Group-triggered recovery: incidents, retries, restarts, alerts, outages (#4-#6).

The timeline follows the reference incident: 10 min grace, reload, verify
after 2 min, retry after 10 min, two attempts, 10 stable minutes to re-arm.
"""
from __future__ import annotations

import asyncio
from datetime import timedelta
from unittest.mock import AsyncMock, patch

import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
    async_mock_service,
)

from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.entity_watchguard.const import (
    CONF_CONNECTIVITY_ENTITY,
    CONF_CONNECTIVITY_SCOPE,
    CONF_GROUP_CHECK_TIMES,
    CONF_GROUPS,
    CONF_MAX_RELOADS_PER_CYCLE,
    CONF_NOTIFY_ENABLED,
    CONF_NOTIFY_SERVICE,
    CONF_STAGE2_DELAY,
    CONF_STAGE2_ENABLED,
    CONF_STAGE2_MIN_AFFECTED,
    DOMAIN,
    EVENT_GROUP_INCIDENT,
    EVENT_RECOVERY_ATTEMPT,
    GROUP_ENTRY,
    GROUP_FAIL_UNKNOWN,
    GROUP_ID,
    GROUP_MEMBERS,
    GROUP_MODE,
    GROUP_NAME,
    GROUP_OVERRIDE_HUB_GUARD,
    GROUP_THRESHOLD,
    SCOPE_ALL,
)

from .conftest import make_hub

DOMAINS = ["sensor", "binary_sensor", "climate"]
MINUTE = timedelta(minutes=1)


def _group(hub, group_id: str = "comfort", **overrides) -> dict:
    return {
        GROUP_ID: group_id,
        GROUP_NAME: group_id,
        GROUP_ENTRY: hub.entry.entry_id,
        GROUP_MEMBERS: list(hub.selected),
        GROUP_THRESHOLD: 3,
        GROUP_MODE: "recover",
        GROUP_OVERRIDE_HUB_GUARD: True,
        **overrides,
    }


def _fail(hass, hub, count: int = 9) -> None:
    for entity_id in hub.selected[:count]:
        hass.states.async_set(entity_id, "unavailable")


def _heal(hass, hub) -> None:
    for entity_id in hub.selected:
        hass.states.async_set(entity_id, "21.0")


@pytest.fixture
def reload(hass):
    with patch.object(hass.config_entries, "async_reload", new_callable=AsyncMock) as mock:
        yield mock


async def _at(coordinator, freezer, minutes: float) -> None:
    """Advance the clock and run one scan."""
    freezer.tick(timedelta(minutes=minutes))
    await coordinator.async_refresh()
    await coordinator.hass.async_block_till_done()


async def _setup(hass, setup_watchguard, groups, **options):
    return await setup_watchguard(DOMAINS, **{CONF_GROUPS: groups}, **options)


def _alerts(calls) -> list:
    """Group alerts only; the legacy per-domain push uses the same service."""
    return [call for call in calls if "reload attempt" in call.data["message"]]


def _phase(coordinator, hub):
    incident = coordinator.incidents.get(hub.entry.entry_id)
    return incident.phase if incident else None


# --- the reference timeline ---------------------------------------------
async def test_two_attempts_then_one_alert(hass, setup_watchguard, freezer, reload, hass_storage):
    hub = make_hub(hass)
    _fail(hass, hub)
    notify = async_mock_service(hass, "notify", "phone")
    events = async_capture_events(hass, EVENT_GROUP_INCIDENT)
    with patch(
        "custom_components.entity_watchguard.coordinator.persistent_notification"
    ) as notifications:
        entry, coordinator = await _setup(
            hass,
            setup_watchguard,
            [_group(hub)],
            **{CONF_NOTIFY_ENABLED: True, CONF_NOTIFY_SERVICE: "notify.phone"},
        )
        assert _phase(coordinator, hub) == "grace"

        await _at(coordinator, freezer, 9.9)
        reload.assert_not_awaited()

        await _at(coordinator, freezer, 0.1)  # 10 min
        assert reload.await_count == 1
        assert _phase(coordinator, hub) == "verifying"
        stored = hass_storage[f"{DOMAIN}.incidents.{entry.entry_id}"]["data"]["incidents"][0]
        assert stored["attempts"] == 1  # saved before the reload ran

        await _at(coordinator, freezer, 2)  # verify: still failed
        assert _phase(coordinator, hub) == "retry_wait"
        await _at(coordinator, freezer, 9.9)
        assert reload.await_count == 1
        await _at(coordinator, freezer, 0.1)  # 10 min later: attempt 2
        assert reload.await_count == 2

        await _at(coordinator, freezer, 2)
        assert _phase(coordinator, hub) == "exhausted"
        assert len(_alerts(notify)) == 1
        assert "still failing after 2 reload attempt(s)" in _alerts(notify)[0].data["message"]
        group_alerts = [
            call for call in notifications.async_create.call_args_list
            if call.args[3].startswith(f"{DOMAIN}__group_")
        ]
        assert len(group_alerts) == 1

        for _ in range(5):
            await _at(coordinator, freezer, 10)
        assert reload.await_count == 2  # no third attempt
        assert len(_alerts(notify)) == 1  # no second alert

        # Back, but re-armed only after 10 stable minutes.
        _heal(hass, hub)
        await _at(coordinator, freezer, 1)
        await _at(coordinator, freezer, 9.5)
        assert _phase(coordinator, hub) == "exhausted"
        await _at(coordinator, freezer, 0.5)
        assert _phase(coordinator, hub) is None
        notifications.async_dismiss.assert_any_call(hass, f"{DOMAIN}__group_{hub.entry.entry_id}")

    kinds = [event.data["event"] for event in events]
    assert kinds == ["detected", "attempt", "verified", "attempt", "verified", "exhausted", "rearmed"]
    exhausted = events[5].data
    assert exhausted["attempts"] == 2 and exhausted["outcome"] == "failed"
    assert len(exhausted["failing"]) == 9


async def test_recovery_after_first_reload(hass, setup_watchguard, freezer, reload):
    hub = make_hub(hass)
    _fail(hass, hub)
    events = async_capture_events(hass, EVENT_GROUP_INCIDENT)
    notify = async_mock_service(hass, "notify", "phone")
    _, coordinator = await _setup(
        hass, setup_watchguard, [_group(hub)], **{CONF_NOTIFY_SERVICE: "notify.phone"}
    )
    await _at(coordinator, freezer, 10)
    _heal(hass, hub)
    await _at(coordinator, freezer, 2)

    assert _phase(coordinator, hub) == "rearming"
    assert events[-1].data["outcome"] == "recovered"
    assert not _alerts(notify)  # failure-only alerts
    await _at(coordinator, freezer, 10)
    assert _phase(coordinator, hub) is None
    assert reload.await_count == 1


async def test_partial_recovery_is_reported_as_partial(hass, setup_watchguard, freezer, reload):
    hub = make_hub(hass)
    _fail(hass, hub)
    events = async_capture_events(hass, EVENT_GROUP_INCIDENT)
    _, coordinator = await _setup(hass, setup_watchguard, [_group(hub)])
    await _at(coordinator, freezer, 10)
    _heal(hass, hub)
    _fail(hass, hub, 2)  # below the threshold of 3, not healthy
    await _at(coordinator, freezer, 2)

    assert events[-1].data["outcome"] == "partial"
    assert sorted(events[-1].data["failing"]) == sorted(hub.selected[:2])
    assert hass.states.get("sensor.entity_watchguard_comfort").attributes["last_outcome"] == "partial"


async def test_self_healing_needs_no_reload(hass, setup_watchguard, freezer, reload):
    hub = make_hub(hass)
    _fail(hass, hub)
    _, coordinator = await _setup(hass, setup_watchguard, [_group(hub)])
    await _at(coordinator, freezer, 5)
    _heal(hass, hub)
    await _at(coordinator, freezer, 1)
    assert _phase(coordinator, hub) is None
    await _at(coordinator, freezer, 20)
    reload.assert_not_awaited()


async def test_failing_again_before_rearm_uses_the_remaining_budget(
    hass, setup_watchguard, freezer, reload
):
    hub = make_hub(hass)
    _fail(hass, hub)
    _, coordinator = await _setup(hass, setup_watchguard, [_group(hub)])
    await _at(coordinator, freezer, 10)
    _heal(hass, hub)
    await _at(coordinator, freezer, 2)
    assert _phase(coordinator, hub) == "rearming"

    _fail(hass, hub)
    await _at(coordinator, freezer, 1)
    assert _phase(coordinator, hub) == "retry_wait"
    await _at(coordinator, freezer, 10)
    await _at(coordinator, freezer, 2)
    assert reload.await_count == 2
    assert _phase(coordinator, hub) == "exhausted"


# --- persistence and errors ---------------------------------------------
async def test_restart_keeps_the_budget_and_the_alert(hass, setup_watchguard, freezer, reload):
    hub = make_hub(hass)
    _fail(hass, hub)
    notify = async_mock_service(hass, "notify", "phone")
    entry, coordinator = await _setup(
        hass, setup_watchguard, [_group(hub)], **{CONF_NOTIFY_SERVICE: "notify.phone"}
    )
    await _at(coordinator, freezer, 10)
    assert reload.await_count == 1

    # Restart in the middle of the verification window.
    assert await hass.config_entries.async_unload(entry.entry_id)
    await _at_nothing(freezer)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = hass.data[DOMAIN][entry.entry_id]
    assert coordinator.incidents[hub.entry.entry_id].attempts == 1

    await _at(coordinator, freezer, 2)
    await _at(coordinator, freezer, 10)
    await _at(coordinator, freezer, 2)
    assert reload.await_count == 2  # not three: the budget survived
    assert _phase(coordinator, hub) == "exhausted"
    assert len(_alerts(notify)) == 1

    # Restart after the alert: it is not sent again.
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = hass.data[DOMAIN][entry.entry_id]
    await _at(coordinator, freezer, 1)
    assert len(_alerts(notify)) == 1


async def _at_nothing(freezer) -> None:
    freezer.tick(timedelta(seconds=30))


async def test_reload_error_still_uses_an_attempt(hass, setup_watchguard, freezer, reload):
    hub = make_hub(hass)
    _fail(hass, hub)
    reload.side_effect = RuntimeError("boom")
    _, coordinator = await _setup(hass, setup_watchguard, [_group(hub)])
    await _at(coordinator, freezer, 10)

    incident = coordinator.incidents[hub.entry.entry_id]
    assert (incident.attempts, incident.last_error) == (1, "boom")
    assert coordinator._reloading == set()  # not stuck "in flight"
    await _at(coordinator, freezer, 2)
    await _at(coordinator, freezer, 10)
    assert reload.await_count == 2


async def test_notify_errors_are_retried_then_given_up(hass, setup_watchguard, freezer, reload):
    hub = make_hub(hass)
    _fail(hass, hub)
    calls = []

    async def _broken(call):
        calls.append(call)
        raise RuntimeError("delivery failed")

    hass.services.async_register("notify", "broken", _broken)
    _, coordinator = await _setup(
        hass, setup_watchguard, [_group(hub)], **{CONF_NOTIFY_SERVICE: "notify.broken"}
    )
    for minutes in (10, 2, 10, 2):
        await _at(coordinator, freezer, minutes)
    assert len(_alerts(calls)) == 1
    await _at(coordinator, freezer, 1)
    await _at(coordinator, freezer, 1)
    await _at(coordinator, freezer, 1)
    await _at(coordinator, freezer, 1)
    assert len(_alerts(calls)) == 3
    assert coordinator.incidents[hub.entry.entry_id].notified is True


# --- coordination -------------------------------------------------------
async def test_hub_guard_holds_unless_overridden(hass, setup_watchguard, freezer, reload):
    hub = make_hub(hass)
    _fail(hass, hub)
    _, coordinator = await _setup(
        hass,
        setup_watchguard,
        [_group(hub, **{GROUP_OVERRIDE_HUB_GUARD: False})],
        **{CONF_STAGE2_MIN_AFFECTED: 50},
    )
    await _at(coordinator, freezer, 15)
    reload.assert_not_awaited()
    incident = coordinator.incidents[hub.entry.entry_id]
    assert (incident.blocked, incident.attempts) == ("hub_guard", 0)
    assert hass.states.get("sensor.entity_watchguard_comfort").attributes["blocked"] == "hub_guard"


async def test_groups_share_one_incident_per_entry(hass, setup_watchguard, freezer, reload):
    hub = make_hub(hass)
    _fail(hass, hub)
    attempts = async_capture_events(hass, EVENT_RECOVERY_ATTEMPT)
    _, coordinator = await _setup(
        hass,
        setup_watchguard,
        [_group(hub), _group(hub, "comfort_strict", **{GROUP_THRESHOLD: 1})],
    )
    await _at(coordinator, freezer, 10)
    assert reload.await_count == 1
    assert attempts[0].data["group_ids"] == ["comfort", "comfort_strict"]
    assert attempts[0].data["trigger"] == "group"


async def test_legacy_stage2_defers_to_the_incident(hass, setup_watchguard, freezer, reload):
    hub = make_hub(hass)
    _fail(hass, hub)
    _, coordinator = await _setup(
        hass,
        setup_watchguard,
        [_group(hub)],
        **{CONF_STAGE2_ENABLED: True, CONF_STAGE2_DELAY: 60, CONF_STAGE2_MIN_AFFECTED: 0},
    )
    for _ in range(9):
        await _at(coordinator, freezer, 1)
    reload.assert_not_awaited()  # stage 2 was due after 1 min, but the incident owns it
    await _at(coordinator, freezer, 1)
    assert reload.await_count == 1


async def test_running_reload_is_not_doubled(hass, setup_watchguard, freezer, reload):
    hub = make_hub(hass)
    _fail(hass, hub)
    _, coordinator = await _setup(hass, setup_watchguard, [_group(hub)])
    coordinator._reloading.add(hub.entry.entry_id)  # e.g. a manual reload in flight
    await _at(coordinator, freezer, 10)
    reload.assert_not_awaited()
    assert coordinator.incidents[hub.entry.entry_id].blocked == "reload_running"
    coordinator._reloading.clear()
    await _at(coordinator, freezer, 1)
    assert reload.await_count == 1


async def test_scheduled_check_runs_at_local_time(hass, setup_watchguard, freezer):
    hub = make_hub(hass)
    _, coordinator = await _setup(
        hass, setup_watchguard, [_group(hub)], **{CONF_GROUP_CHECK_TIMES: ["05:30"]}
    )
    local = dt_util.now().replace(hour=5, minute=29, second=59, microsecond=0)
    freezer.move_to(local + timedelta(days=1))
    with patch.object(type(coordinator), "async_refresh", AsyncMock()) as refresh:
        async_fire_time_changed(hass, local + timedelta(days=1, seconds=1))
        await hass.async_block_till_done()
    assert refresh.await_count == 1


# --- shared network outages ---------------------------------------------
async def test_offline_waits_without_using_attempts(hass, setup_watchguard, freezer, reload):
    hub = make_hub(hass)
    _fail(hass, hub)
    hass.states.async_set("binary_sensor.wan", "off")
    _, coordinator = await _setup(
        hass, setup_watchguard, [_group(hub)], **{CONF_CONNECTIVITY_ENTITY: "binary_sensor.wan"}
    )
    for _ in range(4):
        await _at(coordinator, freezer, 10)
    reload.assert_not_awaited()
    incident = coordinator.incidents[hub.entry.entry_id]
    assert (incident.blocked, incident.attempts) == ("offline", 0)

    hass.states.async_set("binary_sensor.wan", "on")
    await _at(coordinator, freezer, 1)
    assert incident.blocked == "reconnecting"
    # Flapping restarts the stable window.
    hass.states.async_set("binary_sensor.wan", "off")
    await _at(coordinator, freezer, 1)
    hass.states.async_set("binary_sensor.wan", "on")
    await _at(coordinator, freezer, 4)
    reload.assert_not_awaited()
    await _at(coordinator, freezer, 1)  # 5 stable minutes
    assert reload.await_count == 1
    assert incident.attempts == 1


async def test_recovered_during_outage_is_skipped(hass, setup_watchguard, freezer, reload):
    hub = make_hub(hass)
    _fail(hass, hub)
    hass.states.async_set("binary_sensor.wan", "off")
    _, coordinator = await _setup(
        hass, setup_watchguard, [_group(hub)], **{CONF_CONNECTIVITY_ENTITY: "binary_sensor.wan"}
    )
    await _at(coordinator, freezer, 15)
    _heal(hass, hub)
    hass.states.async_set("binary_sensor.wan", "on")
    await _at(coordinator, freezer, 10)
    reload.assert_not_awaited()
    assert _phase(coordinator, hub) is None


async def test_local_integrations_are_judged_on_their_own(hass, setup_watchguard, freezer, reload):
    """mqtt is local_push: a dead internet connection is not its excuse."""
    hub = make_hub(hass, domain="mqtt")
    _fail(hass, hub)
    hass.states.async_set("binary_sensor.wan", "off")
    _, coordinator = await _setup(
        hass, setup_watchguard, [_group(hub)], **{CONF_CONNECTIVITY_ENTITY: "binary_sensor.wan"}
    )
    await _at(coordinator, freezer, 10)
    assert reload.await_count == 1


async def test_scope_all_holds_local_integrations_too(hass, setup_watchguard, freezer, reload):
    hub = make_hub(hass, domain="mqtt")
    _fail(hass, hub)
    _, coordinator = await _setup(
        hass,
        setup_watchguard,
        [_group(hub)],
        **{CONF_CONNECTIVITY_ENTITY: "binary_sensor.wan", CONF_CONNECTIVITY_SCOPE: SCOPE_ALL},
    )
    # The signal doesn't exist (yet) at startup: treated as offline.
    await _at(coordinator, freezer, 10)
    reload.assert_not_awaited()
    assert coordinator.incidents[hub.entry.entry_id].blocked == "offline"


async def test_legacy_stage2_waits_while_offline(hass, setup_watchguard, freezer, reload):
    hub = make_hub(hass)
    _fail(hass, hub, 9)
    for entity_id in hub.others[:91]:
        hass.states.async_set(entity_id, "unavailable")
    hass.states.async_set("binary_sensor.wan", "off")
    _, coordinator = await setup_watchguard(
        DOMAINS,
        **{
            CONF_STAGE2_ENABLED: True,
            CONF_STAGE2_DELAY: 900,
            CONF_CONNECTIVITY_ENTITY: "binary_sensor.wan",
        },
    )
    await _at(coordinator, freezer, 20)
    reload.assert_not_awaited()
    assert all(tracked.stage2_at is None for tracked in coordinator.tracked.values())
    hass.states.async_set("binary_sensor.wan", "on")
    await _at(coordinator, freezer, 6)
    assert reload.await_count == 1


async def test_reconnect_queue_is_bounded(hass, setup_watchguard, freezer, reload):
    hubs = [make_hub(hass, domain=f"hub{index}") for index in range(3)]
    for hub in hubs:
        _fail(hass, hub)
    hass.states.async_set("binary_sensor.wan", "off")
    _, coordinator = await _setup(
        hass,
        setup_watchguard,
        [_group(hub, f"g{index}") for index, hub in enumerate(hubs)],
        **{CONF_CONNECTIVITY_ENTITY: "binary_sensor.wan", CONF_MAX_RELOADS_PER_CYCLE: 1},
    )
    await _at(coordinator, freezer, 15)
    hass.states.async_set("binary_sensor.wan", "on")
    await _at(coordinator, freezer, 6)
    assert reload.await_count == 1
    blocked = sorted(incident.blocked or "" for incident in coordinator.incidents.values())
    assert blocked == ["", "queued", "queued"]
    await _at(coordinator, freezer, 1)
    await _at(coordinator, freezer, 1)
    assert reload.await_count == 3


# --- review regressions -------------------------------------------------
async def test_verification_waits_for_a_slow_reload(hass, setup_watchguard, freezer, reload):
    hub = make_hub(hass)
    _fail(hass, hub)
    gate = asyncio.Event()

    async def _slow(_entry_id):
        await gate.wait()
        return True

    reload.side_effect = _slow
    _, coordinator = await _setup(hass, setup_watchguard, [_group(hub)])
    await _at(coordinator, freezer, 10)
    await _at(coordinator, freezer, 5)  # verify was due after 2 min
    assert _phase(coordinator, hub) == "verifying"  # not blamed while reloading

    gate.set()
    await hass.async_block_till_done()
    await asyncio.sleep(0)
    await _at(coordinator, freezer, 1)
    assert _phase(coordinator, hub) == "verifying"  # 2 min from the reload's end
    _heal(hass, hub)
    await _at(coordinator, freezer, 1)
    assert _phase(coordinator, hub) == "rearming"
    assert reload.await_count == 1


async def test_late_reload_result_does_not_touch_a_newer_incident(
    hass, setup_watchguard, freezer, reload
):
    hub = make_hub(hass)
    _fail(hass, hub)
    _, coordinator = await _setup(hass, setup_watchguard, [_group(hub)])
    await _at(coordinator, freezer, 10)
    incident = coordinator.incidents[hub.entry.entry_id]
    reload.side_effect = RuntimeError("old reload")
    await coordinator._async_reload(hub.entry, "some-older-operation", "group")
    assert incident.last_error is None


async def test_concurrent_scans_alert_once(hass, setup_watchguard, freezer, reload):
    hub = make_hub(hass)
    _fail(hass, hub)
    gate = asyncio.Event()
    calls = []

    async def _slow_notify(call):
        calls.append(call)
        if "reload attempt" in call.data["message"]:  # only the group alert is slow
            await gate.wait()

    hass.services.async_register("notify", "slow", _slow_notify)
    _, coordinator = await _setup(
        hass, setup_watchguard, [_group(hub)], **{CONF_NOTIFY_SERVICE: "notify.slow"}
    )
    for minutes in (10, 2, 10):
        await _at(coordinator, freezer, minutes)
    freezer.tick(timedelta(minutes=2))
    first = hass.async_create_task(coordinator.async_refresh())
    for _ in range(5):
        await asyncio.sleep(0)
    second = hass.async_create_task(coordinator.async_refresh())  # e.g. "Check now"
    for _ in range(5):
        await asyncio.sleep(0)
    gate.set()
    await asyncio.gather(first, second)
    assert len(_alerts(calls)) == 1
    assert reload.await_count == 2


@pytest.mark.parametrize("change", ["remove", "report"])
async def test_incident_leaves_with_its_group(hass, setup_watchguard, freezer, reload, change):
    hub = make_hub(hass)
    _fail(hass, hub)
    events = async_capture_events(hass, EVENT_GROUP_INCIDENT)
    valves = _group(hub, "valves", **{GROUP_MEMBERS: hub.others[:3]})
    _, coordinator = await _setup(hass, setup_watchguard, [_group(hub), valves])
    await _at(coordinator, freezer, 10)
    assert coordinator.incidents[hub.entry.entry_id].group_ids == ["comfort"]

    if change == "remove":
        coordinator.groups.pop("comfort")
    else:
        coordinator.groups["comfort"] = {**coordinator.groups["comfort"], GROUP_MODE: "report"}
    await _at(coordinator, freezer, 2)
    assert _phase(coordinator, hub) is None
    assert events[-1].data["event"] == "cancelled"
    assert "verified" not in [event.data["event"] for event in events[-2:]]
    if change == "report":
        attributes = hass.states.get("sensor.entity_watchguard_comfort").attributes
        assert attributes["attempts"] == 0 and attributes["next_check"] is None

    for entity_id in hub.others[:3]:
        hass.states.async_set(entity_id, "unavailable")
    await _at(coordinator, freezer, 1)
    incident = coordinator.incidents[hub.entry.entry_id]
    assert (incident.group_ids, incident.attempts) == (["valves"], 0)  # fresh budget


async def test_manual_escalation_has_its_own_reload_cap(hass, setup_watchguard, freezer, reload):
    hub = make_hub(hass)
    _fail(hass, hub)
    async_mock_service(hass, "homeassistant", "update_entity")
    _, coordinator = await _setup(hass, setup_watchguard, [], **{CONF_STAGE2_MIN_AFFECTED: 0})
    await _at(coordinator, freezer, 1)
    reload.assert_not_awaited()
    coordinator._cycle_reloads = coordinator.options[CONF_MAX_RELOADS_PER_CYCLE]  # last scan used it up
    await coordinator.async_recover_now(entity_ids=[hub.selected[0]], escalate=True)
    assert reload.await_count == 1


async def test_hub_guard_counts_group_failures_it_cannot_see(hass, setup_watchguard, freezer, reload):
    entry = MockConfigEntry(domain="small_cloud", title="Small")
    entry.add_to_hass(hass)
    entry.mock_state(hass, ConfigEntryState.LOADED)
    registry = er.async_get(hass)
    members = [
        registry.async_get_or_create("sensor", "small_cloud", f"s{i}", config_entry=entry).entity_id
        for i in range(3)
    ]
    for entity_id in members:
        hass.states.async_set(entity_id, "unknown")  # not "unavailable": no domain tracking
    group = {
        GROUP_ID: "small",
        GROUP_ENTRY: entry.entry_id,
        GROUP_MEMBERS: members,
        GROUP_THRESHOLD: 3,
        GROUP_MODE: "recover",
        GROUP_FAIL_UNKNOWN: True,
    }
    _, coordinator = await _setup(hass, setup_watchguard, [group], **{CONF_STAGE2_MIN_AFFECTED: 50})
    await _at(coordinator, freezer, 10)
    assert reload.await_count == 1  # 3 of 3 down is not a hub-guard case


async def test_recovered_before_the_alert_retry_sends_nothing(hass, setup_watchguard, freezer, reload):
    hub = make_hub(hass)
    _fail(hass, hub)
    calls = []

    async def _broken(call):
        calls.append(call)
        raise RuntimeError("delivery failed")

    hass.services.async_register("notify", "broken", _broken)
    with patch(
        "custom_components.entity_watchguard.coordinator.persistent_notification"
    ) as notifications:
        _, coordinator = await _setup(
            hass,
            setup_watchguard,
            [_group(hub)],
            **{CONF_NOTIFY_ENABLED: True, CONF_NOTIFY_SERVICE: "notify.broken"},
        )
        for minutes in (10, 2, 10, 2):
            await _at(coordinator, freezer, minutes)
        assert len(_alerts(calls)) == 1
        await _at(coordinator, freezer, 1)  # retry while still failed
        assert len(_alerts(calls)) == 2
        group_alerts = [
            call for call in notifications.async_create.call_args_list
            if call.args[3].startswith(f"{DOMAIN}__group_")
        ]
        assert len(group_alerts) == 1  # the notification itself is not re-created

        _heal(hass, hub)
        await _at(coordinator, freezer, 1)
        assert len(_alerts(calls)) == 2  # nothing about an outage that is over
        assert coordinator.incidents[hub.entry.entry_id].notified is True


async def test_relapse_after_the_last_attempt_reports_failed(hass, setup_watchguard, freezer, reload):
    hub = make_hub(hass)
    _fail(hass, hub)
    events = async_capture_events(hass, EVENT_GROUP_INCIDENT)
    _, coordinator = await _setup(hass, setup_watchguard, [_group(hub)])
    for minutes in (10, 2, 10):
        await _at(coordinator, freezer, minutes)
    _heal(hass, hub)
    await _at(coordinator, freezer, 2)
    assert _phase(coordinator, hub) == "rearming"

    _fail(hass, hub)
    await _at(coordinator, freezer, 1)
    assert [event.data["event"] for event in events[-2:]] == ["relapsed", "exhausted"]
    assert events[-1].data["outcome"] == "failed"


async def test_new_group_incident_beats_legacy_stage2_in_the_same_scan(
    hass, setup_watchguard, freezer, reload
):
    hub = make_hub(hass)
    _fail(hass, hub, 2)  # below the threshold of 3
    _, coordinator = await _setup(
        hass,
        setup_watchguard,
        [_group(hub)],
        **{CONF_STAGE2_ENABLED: True, CONF_STAGE2_DELAY: 60, CONF_STAGE2_MIN_AFFECTED: 0},
    )
    await _at(coordinator, freezer, 0.5)
    _fail(hass, hub, 3)  # the group fails in the scan stage 2 becomes due
    await _at(coordinator, freezer, 1)
    reload.assert_not_awaited()
    assert _phase(coordinator, hub) == "grace"


async def test_clear_service_and_removal_clean_up_group_state(
    hass, setup_watchguard, freezer, reload, hass_storage
):
    hub = make_hub(hass)
    _fail(hass, hub)
    with patch(
        "custom_components.entity_watchguard.coordinator.persistent_notification"
    ) as notifications:
        entry, coordinator = await _setup(
            hass, setup_watchguard, [_group(hub)], **{CONF_NOTIFY_ENABLED: True}
        )
        for minutes in (10, 2, 10, 2):
            await _at(coordinator, freezer, minutes)
        assert _phase(coordinator, hub) == "exhausted"
        await hass.services.async_call(DOMAIN, "clear_notifications", blocking=True)
        notifications.async_dismiss.assert_any_call(hass, f"{DOMAIN}__group_{hub.entry.entry_id}")

    key = f"{DOMAIN}.incidents.{entry.entry_id}"
    assert key in hass_storage
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert key not in hass_storage
