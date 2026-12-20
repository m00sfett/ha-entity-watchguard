"""Health groups: membership, thresholds, failure states (#2, #3)."""
from __future__ import annotations

from datetime import timedelta
from unittest.mock import AsyncMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import State
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.entity_watchguard.const import (
    CONF_GROUPS,
    CONF_STAGE2_DELAY,
    CONF_STAGE2_ENABLED,
    CONF_STARTUP_DELAY,
    GROUP_ENTRY,
    GROUP_FAIL_MISSING,
    GROUP_FAIL_UNKNOWN,
    GROUP_ID,
    GROUP_MAX,
    GROUP_MEMBERS,
    GROUP_MIN,
    GROUP_NAME,
    GROUP_STALE_AFTER,
    GROUP_THRESHOLD,
    GROUP_THRESHOLD_TYPE,
    THRESHOLD_PERCENT,
)
from custom_components.entity_watchguard.groups import (
    member_failure,
    normalize_group,
    threshold_reached,
    validate_group,
    with_defaults,
)

from custom_components.entity_watchguard.incidents import dump_incidents, load_incidents

from .conftest import backdate, make_hub

DOMAINS = ["sensor", "binary_sensor", "climate"]


def _group(hub, **overrides) -> dict:
    return {
        GROUP_ID: "comfort",
        GROUP_NAME: "Comfort temperatures",
        GROUP_ENTRY: hub.entry.entry_id,
        GROUP_MEMBERS: list(hub.selected),
        GROUP_THRESHOLD: 3,
        **overrides,
    }


async def _health(hass, setup_watchguard, *groups, **options):
    _, coordinator = await setup_watchguard(DOMAINS, **{CONF_GROUPS: list(groups)}, **options)
    return coordinator


# --- thresholds ---------------------------------------------------------
@pytest.mark.parametrize(
    ("threshold_type", "threshold", "affected", "selected", "reached"),
    [
        ("count", 3, 2, 9, False),
        ("count", 3, 3, 9, True),  # inclusive
        ("count", 3, 0, 9, False),
        ("percent", 50, 2, 4, True),  # inclusive
        ("percent", 50, 4, 9, False),  # 44 %
        ("percent", 50, 5, 9, True),
        ("percent", 50, 0, 0, False),
    ],
)
def test_threshold_reached(threshold_type, threshold, affected, selected, reached):
    assert threshold_reached(threshold_type, threshold, affected, selected) is reached


# --- validation ---------------------------------------------------------
async def test_valid_group_has_no_errors(hass):
    hub = make_hub(hass)
    assert validate_group(hass, _group(hub), [], "own") == {}


@pytest.mark.parametrize(
    ("change", "field", "error"),
    [
        ({GROUP_ID: "Bad Id"}, GROUP_ID, "invalid_group_id"),
        ({GROUP_ID: ""}, GROUP_ID, "invalid_group_id"),
        ({GROUP_MEMBERS: []}, GROUP_MEMBERS, "empty_group"),
        ({GROUP_MEMBERS: ["sensor.does_not_exist"]}, GROUP_MEMBERS, "unknown_member"),
        ({GROUP_ENTRY: "missing"}, GROUP_ENTRY, "unknown_entry"),
        ({GROUP_THRESHOLD: 0}, GROUP_THRESHOLD, "impossible_threshold"),
        ({GROUP_THRESHOLD: 10}, GROUP_THRESHOLD, "impossible_threshold"),  # 10 of 9
        ({GROUP_THRESHOLD: 2.5}, GROUP_THRESHOLD, "impossible_threshold"),
        ({GROUP_THRESHOLD_TYPE: THRESHOLD_PERCENT, GROUP_THRESHOLD: 0}, GROUP_THRESHOLD, "impossible_threshold"),
        ({GROUP_THRESHOLD_TYPE: THRESHOLD_PERCENT, GROUP_THRESHOLD: 101}, GROUP_THRESHOLD, "impossible_threshold"),
        ({GROUP_MIN: 5, GROUP_MAX: 1}, GROUP_MAX, "invalid_bounds"),
    ],
)
async def test_invalid_groups_are_rejected(hass, change, field, error):
    hub = make_hub(hass)
    assert validate_group(hass, _group(hub, **change), [], "own")[field] == error


async def test_duplicate_id_foreign_and_duplicate_members(hass):
    hub = make_hub(hass)
    other = MockConfigEntry(domain="other")
    other.add_to_hass(hass)
    registry = er.async_get(hass)
    foreign = registry.async_get_or_create("sensor", "other", "x", config_entry=other).entity_id
    uuid = registry.async_get(hub.selected[0]).id

    assert validate_group(hass, _group(hub), [_group(hub)], "own")[GROUP_ID] == "duplicate_group_id"
    members = [*hub.selected, foreign]
    assert validate_group(hass, _group(hub, **{GROUP_MEMBERS: members}), [], "own") == {
        GROUP_MEMBERS: "foreign_member"
    }
    # The same entity once by id and once by registry id is still a duplicate.
    members = [hub.selected[0], uuid]
    errors = validate_group(hass, _group(hub, **{GROUP_MEMBERS: members, GROUP_THRESHOLD: 1}), [], "own")
    assert errors == {GROUP_MEMBERS: "duplicate_member"}
    # A group can't watch Entity Watchguard itself.
    assert validate_group(hass, _group(hub), [], hub.entry.entry_id)[GROUP_ENTRY] == "unknown_entry"


# --- evaluation and legacy ----------------------------------------------
async def test_no_groups_keeps_legacy_behaviour(hass, setup_watchguard):
    hub = make_hub(hass)
    _, coordinator = await setup_watchguard(DOMAINS)
    assert coordinator.data["groups"] == {}
    states = [state.entity_id for state in hass.states.async_all("sensor")]
    assert not any("comfort" in entity_id and "watchguard" in entity_id for entity_id in states)
    assert hub  # the hub's own entities are untouched


async def test_group_flags_the_reference_case_the_ratio_misses(hass, setup_watchguard):
    """All nine readings gone (5.9 % of the entry): the group fails, stage 2 doesn't fire."""
    hub = make_hub(hass)
    for entity_id in hub.selected:
        hass.states.async_set(entity_id, "unavailable")
    coordinator = await _health(
        hass, setup_watchguard, _group(hub), **{CONF_STAGE2_ENABLED: True, CONF_STAGE2_DELAY: 900}
    )

    health = coordinator.group_health["comfort"]
    assert (health.health, health.affected, health.selected) == ("failed", 9, 9)
    assert health.reason == "9 of 9 failing (threshold 3): unavailable"

    backdate(coordinator, 4000)
    with patch.object(hass.config_entries, "async_reload", new_callable=AsyncMock) as reload:
        await coordinator.async_refresh()
        await hass.async_block_till_done()
    # New groups only report: no reload from the group, and the ratio guard
    # keeps stage 2 out too.
    reload.assert_not_awaited()


@pytest.mark.parametrize(("down", "health"), [(0, "healthy"), (2, "degraded"), (3, "failed")])
async def test_group_health_and_sensor(hass, setup_watchguard, down, health):
    hub = make_hub(hass)
    for entity_id in hub.selected[:down]:
        hass.states.async_set(entity_id, "unavailable")
    coordinator = await _health(hass, setup_watchguard, _group(hub))

    state = hass.states.get("sensor.entity_watchguard_comfort_temperatures")
    assert state.state == health
    assert state.attributes["affected"] == down
    assert state.attributes["selected"] == 9
    assert state.attributes["threshold"] == 3
    assert state.attributes["mode"] == "report"
    assert state.attributes["phase"] == "idle"
    assert state.attributes["blocked"] == ("report_only" if down else None)
    assert coordinator.group_health["comfort"].health == health


async def test_group_is_starting_during_warm_up(hass, setup_watchguard):
    hub = make_hub(hass)
    coordinator = await _health(hass, setup_watchguard, _group(hub), **{CONF_STARTUP_DELAY: 300})
    assert coordinator.group_health["comfort"].health == "starting"


async def test_group_follows_a_renamed_member(hass, setup_watchguard):
    hub = make_hub(hass)
    group = normalize_group(hass, _group(hub, **{GROUP_THRESHOLD: 1}))
    assert all("." not in member for member in group[GROUP_MEMBERS])  # registry ids

    registry = er.async_get(hass)
    old = hub.selected[0]
    registry.async_update_entity(old, new_entity_id="sensor.renamed_comfort")
    hass.states.async_remove(old)
    hass.states.async_set("sensor.renamed_comfort", "unavailable")
    coordinator = await _health(hass, setup_watchguard, group)

    assert coordinator.group_health["comfort"].failing == {"sensor.renamed_comfort": "unavailable"}


async def test_disabled_members_leave_the_count(hass, setup_watchguard):
    hub = make_hub(hass)
    registry = er.async_get(hass)
    for entity_id in hub.selected[:3]:
        registry.async_update_entity(entity_id, disabled_by=er.RegistryEntryDisabler.USER)
        hass.states.async_remove(entity_id)
    coordinator = await _health(hass, setup_watchguard, _group(hub, **{GROUP_FAIL_MISSING: True}))

    health = coordinator.group_health["comfort"]
    # Disabled is a decision, not an outage: not missing, not counted.
    assert (health.health, health.selected, len(health.disabled)) == ("healthy", 6, 3)


# --- failure states -----------------------------------------------------
async def test_unknown_counts_only_when_opted_in(hass, setup_watchguard):
    hub = make_hub(hass)
    for entity_id in hub.selected[:3]:
        hass.states.async_set(entity_id, "unknown")
    coordinator = await _health(
        hass,
        setup_watchguard,
        _group(hub),
        _group(hub, **{GROUP_ID: "strict", GROUP_FAIL_UNKNOWN: True}),
    )
    assert coordinator.group_health["comfort"].health == "healthy"
    assert coordinator.group_health["strict"].health == "failed"
    assert set(coordinator.group_health["strict"].failing.values()) == {"unknown"}


async def test_missing_counts_only_when_opted_in(hass, setup_watchguard):
    hub = make_hub(hass)
    registry = er.async_get(hass)
    hass.states.async_remove(hub.selected[0])  # registered, no state
    hass.states.async_remove(hub.selected[1])
    registry.async_remove(hub.selected[1])  # gone from the registry too
    groups = (
        _group(hub, **{GROUP_THRESHOLD: 1}),
        _group(hub, **{GROUP_ID: "strict", GROUP_THRESHOLD: 1, GROUP_FAIL_MISSING: True}),
    )
    coordinator = await _health(hass, setup_watchguard, *groups)
    assert coordinator.group_health["comfort"].health == "healthy"
    assert coordinator.group_health["strict"].failing == {
        hub.selected[0]: "missing",
        hub.selected[1]: "missing",
    }


async def test_stale_means_no_report_not_an_unchanged_value(hass, setup_watchguard, freezer):
    hub = make_hub(hass)
    coordinator = await _health(
        hass, setup_watchguard, _group(hub, **{GROUP_THRESHOLD: 1, GROUP_STALE_AFTER: 300})
    )
    assert coordinator.group_health["comfort"].health == "healthy"

    freezer.tick(timedelta(seconds=400))
    # Eight sensors confirm their unchanged value, one stays silent.
    for entity_id in hub.selected[1:]:
        hass.states.async_set(entity_id, "21.0")
    await coordinator.async_refresh()
    assert coordinator.group_health["comfort"].failing == {hub.selected[0]: "stale"}


@pytest.mark.parametrize(
    ("value", "reason"),
    [("0", None), ("0.0", None), ("40", None), ("-0.5", "out_of_range"), ("41", "out_of_range"), ("abc", "not_numeric")],
)
async def test_numeric_bounds_accept_zero(hass, setup_watchguard, value, reason):
    hub = make_hub(hass)
    hass.states.async_set(hub.selected[0], value)
    coordinator = await _health(
        hass, setup_watchguard, _group(hub, **{GROUP_THRESHOLD: 1, GROUP_MIN: 0, GROUP_MAX: 40})
    )
    assert coordinator.group_health["comfort"].failing.get(hub.selected[0]) == reason


async def test_bound_of_zero_is_a_bound(hass, setup_watchguard):
    hub = make_hub(hass)
    hass.states.async_set(hub.selected[0], "0.1")
    coordinator = await _health(
        hass,
        setup_watchguard,
        _group(hub, **{GROUP_MEMBERS: hub.selected[:1], GROUP_THRESHOLD: 1, GROUP_MAX: 0}),
    )
    assert coordinator.group_health["comfort"].failing == {hub.selected[0]: "out_of_range"}


async def test_group_sensor_removed_with_its_group(hass, setup_watchguard):
    hub = make_hub(hass)
    entry, _ = await setup_watchguard(DOMAINS, **{CONF_GROUPS: [_group(hub)]})
    registry = er.async_get(hass)
    assert registry.async_get_entity_id("sensor", "entity_watchguard", f"{entry.entry_id}__group_comfort")

    hass.config_entries.async_update_entry(entry, options={**entry.options, CONF_GROUPS: []})
    await hass.async_block_till_done()
    assert not registry.async_get_entity_id(
        "sensor", "entity_watchguard", f"{entry.entry_id}__group_comfort"
    )
    assert hub.entry.state is ConfigEntryState.LOADED


async def test_count_threshold_counts_enabled_members_only(hass):
    hub = make_hub(hass)
    er.async_get(hass).async_update_entity(
        hub.selected[0], disabled_by=er.RegistryEntryDisabler.USER
    )
    errors = validate_group(hass, _group(hub, **{GROUP_THRESHOLD: 9}), [], "own")
    assert errors[GROUP_THRESHOLD] == "impossible_threshold"  # only 8 can fail
    assert validate_group(hass, _group(hub, **{GROUP_THRESHOLD: 8}), [], "own") == {}


@pytest.mark.parametrize("value", ["nan", "inf", "-inf"])
def test_non_finite_readings_are_not_numeric(value):
    group = with_defaults({GROUP_MIN: 0, GROUP_MAX: 30})
    state = State("sensor.x", value)
    assert member_failure(group, state, dt_util.utcnow()) == "not_numeric"
    assert member_failure({**group, GROUP_MAX: None}, state, dt_util.utcnow()) == "not_numeric"


# --- stored incidents ---------------------------------------------------
_NOW = "2026-12-20T10:00:00+00:00"
_VALID = {
    "config_entry_id": "hub",
    "group_ids": ["comfort"],
    "started": _NOW,
    "phase": "verifying",
    "next_check": _NOW,
}


def test_valid_incident_round_trips():
    incidents = load_incidents({"incidents": [_VALID]})
    assert load_incidents(dump_incidents(incidents)) == incidents
    assert incidents["hub"].next_check.tzinfo is not None


@pytest.mark.parametrize(
    "change",
    [
        {"next_check": "bad-timestamp"},
        {"next_check": "2026-12-20T10:00:00"},  # naive
        {"next_check": None},  # due phase without a due time
        {"started": None},
        {"phase": "nonsense"},
        {"group_ids": None},
    ],
)
def test_corrupt_incidents_are_skipped(change):
    assert load_incidents({"incidents": [{**_VALID, **change}, {**_VALID, "config_entry_id": "ok"}]}) == {
        "ok": load_incidents({"incidents": [{**_VALID, "config_entry_id": "ok"}]})["ok"]
    }


@pytest.mark.parametrize("stored", [None, [], "x", {"incidents": None}, {"incidents": "x"}, {}])
def test_corrupt_storage_loads_nothing(stored):
    assert load_incidents(stored) == {}


def test_exhausted_incident_needs_no_next_check():
    incident = load_incidents({"incidents": [{**_VALID, "phase": "exhausted", "next_check": None}]})
    assert incident["hub"].phase == "exhausted"
