"""Config entry diagnostics."""
from __future__ import annotations

from custom_components.entity_watchguard.diagnostics import (
    async_get_config_entry_diagnostics,
)


async def test_diagnostics_report_tracked_entities(hass, setup_watchguard):
    hass.states.async_set("light.kitchen", "unavailable")
    entry, coordinator = await setup_watchguard()

    data = await async_get_config_entry_diagnostics(hass, entry)

    assert data["warming_up"] is False
    assert data["totals"]["light"] == 1
    assert data["tracked"]["light.kitchen"]["attempts"] == 0
    assert data["tracked"]["light.kitchen"]["first_unavailable"] is not None
    assert data["options"]["monitored_domains"] == ["light", "switch"]
    # light.kitchen has no device: counted, but not listed as a device.
    assert data["devices"] == {}
    assert data["entities_without_device"] == 1


async def test_diagnostics_report_groups_and_incidents(hass, setup_watchguard):
    from custom_components.entity_watchguard.const import CONF_GROUPS

    from .conftest import make_hub

    hub = make_hub(hass)
    for entity_id in hub.selected[:3]:
        hass.states.async_set(entity_id, "unavailable")
    group = {
        "id": "comfort",
        "config_entry_id": hub.entry.entry_id,
        "entities": hub.selected,
        "threshold": 3,
        "mode": "recover",
    }
    entry, _ = await setup_watchguard(["sensor"], **{CONF_GROUPS: [group]})

    data = await async_get_config_entry_diagnostics(hass, entry)

    assert data["groups"]["comfort"]["health"] == "failed"
    assert data["groups"]["comfort"]["affected"] == 3
    incident = data["incidents"][hub.entry.entry_id]
    assert (incident["phase"], incident["attempts"], incident["group_ids"]) == ("grace", 0, ["comfort"])
