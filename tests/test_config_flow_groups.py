"""Options flow for health groups and group recovery settings (#7)."""
from __future__ import annotations

from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er

from custom_components.entity_watchguard.const import (
    CONF_CONNECTIVITY_ENTITY,
    CONF_GROUP_CHECK_TIMES,
    CONF_GROUP_MAX_ATTEMPTS,
    CONF_GROUPS,
    GROUP_ENTRY,
    GROUP_ID,
    GROUP_MAX,
    GROUP_MEMBERS,
    GROUP_MIN,
    GROUP_MODE,
    GROUP_NAME,
    GROUP_THRESHOLD,
)

from .conftest import make_hub


async def _open(hass, entry, *path: str):
    """Options flow → Health groups menu → the given steps."""
    result = await hass.config_entries.options.async_init(entry.entry_id)
    for next_step in ("groups", *path):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"next_step_id": next_step}
        )
    return result


def _form(hub, **overrides) -> dict:
    return {
        GROUP_ID: "comfort",
        GROUP_NAME: "Comfort",
        GROUP_ENTRY: hub.entry.entry_id,
        GROUP_MEMBERS: list(hub.selected),
        "threshold_type": "count",
        GROUP_THRESHOLD: 3,
        GROUP_MODE: "report",
        "override_hub_guard": False,
        "fail_unknown": False,
        "fail_missing": False,
        "stale_after": 0,
        **overrides,
    }


async def test_menu_offers_edit_only_with_groups(hass, setup_watchguard):
    entry, _ = await setup_watchguard()
    result = await _open(hass, entry)
    assert result["menu_options"] == ["group_add", "group_settings"]


async def test_add_group_stores_registry_ids(hass, setup_watchguard):
    hub = make_hub(hass)
    entry, _ = await setup_watchguard(["sensor"])
    result = await _open(hass, entry, "group_add")
    assert result["step_id"] == "group_add"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], _form(hub, **{GROUP_MIN: 0})
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    group = entry.options[CONF_GROUPS][0]
    registry = er.async_get(hass)
    assert group[GROUP_MEMBERS] == [registry.async_get(e).id for e in hub.selected]
    assert group[GROUP_MIN] == 0 and group[GROUP_MAX] is None
    assert group[GROUP_THRESHOLD] == 3 and isinstance(group[GROUP_THRESHOLD], int)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.entity_watchguard_comfort").state == "healthy"


async def test_add_group_rejects_foreign_members(hass, setup_watchguard):
    hub = make_hub(hass)
    other = make_hub(hass, domain="other_hub")
    entry, _ = await setup_watchguard(["sensor"])
    result = await _open(hass, entry, "group_add")
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], _form(hub, **{GROUP_MEMBERS: [hub.selected[0], other.selected[0]]})
    )
    assert result["type"] == FlowResultType.FORM
    assert result["errors"] == {GROUP_MEMBERS: "foreign_member", GROUP_THRESHOLD: "impossible_threshold"}


async def test_edit_and_remove_group(hass, setup_watchguard):
    hub = make_hub(hass)
    entry, _ = await setup_watchguard(["sensor"])
    result = await _open(hass, entry, "group_add")
    await hass.config_entries.options.async_configure(result["flow_id"], _form(hub))
    await hass.async_block_till_done()

    result = await _open(hass, entry, "group_edit")
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {GROUP_ID: "comfort"}
    )
    assert result["step_id"] == "group_change"
    form = _form(hub, **{GROUP_THRESHOLD: 5, GROUP_MODE: "recover"})
    del form[GROUP_ID]  # the id can't be changed
    result = await hass.config_entries.options.async_configure(result["flow_id"], form)
    assert result["type"] == FlowResultType.CREATE_ENTRY
    (group,) = entry.options[CONF_GROUPS]
    assert (group[GROUP_ID], group[GROUP_THRESHOLD], group[GROUP_MODE]) == ("comfort", 5, "recover")
    await hass.async_block_till_done()

    result = await _open(hass, entry, "group_remove")
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {GROUP_ID: ["comfort"]}
    )
    assert entry.options[CONF_GROUPS] == []


async def test_group_settings_validate_check_times(hass, setup_watchguard):
    entry, _ = await setup_watchguard()
    result = await _open(hass, entry, "group_settings")
    base = {
        "group_recover_delay": 600,
        "group_verify_delay": 120,
        "group_retry_delay": 600,
        CONF_GROUP_MAX_ATTEMPTS: 2,
        "group_rearm_delay": 600,
        "connectivity_stable": 300,
        "connectivity_scope": "cloud",
    }
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**base, CONF_GROUP_CHECK_TIMES: ["5:30"]}
    )
    assert result["errors"] == {CONF_GROUP_CHECK_TIMES: "invalid_time"}

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**base, CONF_GROUP_CHECK_TIMES: ["05:30"]}
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_GROUP_CHECK_TIMES] == ["05:30"]
    assert entry.options[CONF_CONNECTIVITY_ENTITY] == ""  # cleared means off


async def test_group_settings_reject_own_entity_as_connectivity(hass, setup_watchguard):
    entry, _ = await setup_watchguard()
    own = next(
        e.entity_id
        for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
        if e.domain == "binary_sensor"
    )
    result = await _open(hass, entry, "group_settings")
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "group_recover_delay": 600,
            "group_verify_delay": 120,
            "group_retry_delay": 600,
            CONF_GROUP_MAX_ATTEMPTS: 2,
            "group_rearm_delay": 600,
            CONF_CONNECTIVITY_ENTITY: own,
            "connectivity_stable": 300,
            "connectivity_scope": "cloud",
        },
    )
    assert result["errors"] == {CONF_CONNECTIVITY_ENTITY: "own_entity"}
