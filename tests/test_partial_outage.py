"""Partial outages of a hub-style entry under the legacy (domain-wide) rules.

These pin the behaviour health groups are measured against: stage 2 is off by
default, and when enabled, its `stage2_min_affected` guard divides tracked
outages by *all* enabled registry entities of the entry. A hub that keeps its
climate entities while losing the few sensors that matter never reaches 50 %.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import entity_registry as er

from custom_components.entity_watchguard.const import (
    CONF_RELOAD_COOLDOWN,
    CONF_STAGE2_DELAY,
    CONF_STAGE2_ENABLED,
)

from .conftest import backdate, make_hub

DOMAINS = ["sensor", "binary_sensor", "climate"]
STAGE2 = {CONF_STAGE2_ENABLED: True, CONF_STAGE2_DELAY: 900, CONF_RELOAD_COOLDOWN: 60}


def _fail(hass, entity_ids) -> None:
    for entity_id in entity_ids:
        hass.states.async_set(entity_id, "unavailable")


async def _reloads(hass, coordinator) -> list[str]:
    """Run one scan past the stage 2 delay and return the reloaded entry ids."""
    await coordinator.async_refresh()
    backdate(coordinator, 1000)
    with patch.object(hass.config_entries, "async_reload", new_callable=AsyncMock) as reload:
        await coordinator.async_refresh()
        await hass.async_block_till_done()
    return [call.args[0] for call in reload.await_args_list]


async def test_hub_has_152_enabled_entities(hass):
    hub = make_hub(hass)
    registry = er.async_get(hass)
    owned = er.async_entries_for_config_entry(registry, hub.entry.entry_id)
    assert len(owned) == 152
    assert len(hub.selected) == 9
    assert sorted({entity.domain for entity in owned}) == sorted(DOMAINS)


async def test_default_options_never_reload(hass, setup_watchguard):
    """Stage 2 ships disabled: even a 100-entity outage reloads nothing."""
    hub = make_hub(hass)
    _fail(hass, hub.selected + hub.others[:91])
    _, coordinator = await setup_watchguard(DOMAINS, **{CONF_STAGE2_DELAY: 900})

    assert await _reloads(hass, coordinator) == []
    assert coordinator.data["total"] == 100


@pytest.mark.parametrize(
    ("selected_down", "others_down", "reloaded"),
    [
        (0, 0, False),
        (2, 0, False),  # 1.3 %
        (3, 0, False),  # 2.0 %
        (9, 0, False),  # 5.9 % — every reading that matters is gone
        (9, 41, False),  # 50 entities, 32.9 %
        (9, 91, True),  # 100 entities, 65.8 % — the observed outage
        (0, 76, True),  # exactly 50 %: the boundary is inclusive
        (0, 75, False),  # 49.3 %
    ],
)
async def test_stage2_guard_counts_the_whole_entry(
    hass, setup_watchguard, selected_down, others_down, reloaded
):
    hub = make_hub(hass)
    _fail(hass, hub.selected[:selected_down] + hub.others[:others_down])
    _, coordinator = await setup_watchguard(DOMAINS, **STAGE2)

    assert await _reloads(hass, coordinator) == ([hub.entry.entry_id] if reloaded else [])


async def test_outages_elsewhere_do_not_count(hass, setup_watchguard):
    """Entities of another entry are tracked but never enter this entry's ratio."""
    hub = make_hub(hass)
    other = MockConfigEntry(domain="other")
    other.add_to_hass(hass)
    other.mock_state(hass, ConfigEntryState.LOADED)
    registry = er.async_get(hass)
    for index in range(200):
        entity_id = registry.async_get_or_create(
            "sensor", "other", f"o{index}", config_entry=other
        ).entity_id
        hass.states.async_set(entity_id, "unavailable")
    _fail(hass, hub.selected)

    _, coordinator = await setup_watchguard(DOMAINS, **STAGE2)

    assert await _reloads(hass, coordinator) == [other.entry_id]


async def test_disabled_entities_leave_the_denominator(hass, setup_watchguard):
    """Disabling 52 entities turns 50 outages into exactly half of the entry."""
    hub = make_hub(hass)
    registry = er.async_get(hass)
    for entity_id in hub.others[-52:]:
        registry.async_update_entity(entity_id, disabled_by=er.RegistryEntryDisabler.USER)
        hass.states.async_remove(entity_id)
    _fail(hass, hub.selected + hub.others[:41])

    _, coordinator = await setup_watchguard(DOMAINS, **STAGE2)

    assert await _reloads(hass, coordinator) == [hub.entry.entry_id]
