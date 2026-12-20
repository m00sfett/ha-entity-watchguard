"""Health groups: a few explicitly chosen entities that decide an entry's health.

The domain-wide scan answers "what is unavailable". A group answers "is this
integration doing its job": nine comfort-temperature sensors of a 152-entity
hub can all be gone while the hub's climate entities, and with them any
ratio over the whole entry, look fine.

A group is a plain dict in entry.options (see GROUP_* in const.py). Members
are stored as entity registry ids, so renaming an entity keeps the group.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er

from .const import (
    GROUP_DEFAULTS,
    GROUP_ENTRY,
    GROUP_FAIL_MISSING,
    GROUP_FAIL_UNKNOWN,
    GROUP_ID,
    GROUP_MAX,
    GROUP_MEMBERS,
    GROUP_MIN,
    GROUP_MODE,
    GROUP_NAME,
    GROUP_STALE_AFTER,
    GROUP_THRESHOLD,
    GROUP_THRESHOLD_TYPE,
    HEALTH_DEGRADED,
    HEALTH_FAILED,
    HEALTH_HEALTHY,
    HEALTH_STARTING,
    REASON_MISSING,
    REASON_NOT_NUMERIC,
    REASON_OUT_OF_RANGE,
    REASON_STALE,
    REASON_UNAVAILABLE,
    REASON_UNKNOWN,
    THRESHOLD_COUNT,
    THRESHOLD_PERCENT,
)

GROUP_ID_PATTERN = re.compile(r"^[a-z0-9_]+$")


def with_defaults(group: dict) -> dict:
    return {**GROUP_DEFAULTS, **group}


@dataclass(slots=True)
class GroupHealth:
    """One evaluation of a group."""

    group_id: str
    name: str
    config_entry_id: str
    mode: str
    threshold_type: str
    threshold: float
    health: str
    # Enabled members that resolve to an entity; the yardstick for the threshold.
    selected: int = 0
    # entity_id -> REASON_*
    failing: dict[str, str] = field(default_factory=dict)
    # Members whose registry entry is disabled: not counted either way.
    disabled: list[str] = field(default_factory=list)

    @property
    def affected(self) -> int:
        return len(self.failing)

    @property
    def reason(self) -> str:
        """Short, stable explanation for logs, attributes and events."""
        if self.health == HEALTH_STARTING:
            return "waiting for Home Assistant to finish starting"
        unit = "%" if self.threshold_type == THRESHOLD_PERCENT else ""
        text = f"{self.affected} of {self.selected} failing (threshold {self.threshold:g}{unit})"
        if self.failing:
            kinds = sorted(set(self.failing.values()))
            text += f": {', '.join(kinds)}"
        return text


def resolve_member(registry: er.EntityRegistry, member: str) -> er.RegistryEntry | None:
    """Registry entry for a stored member (registry id or entity id)."""
    return registry.async_get(member)


def member_failure(group: dict, state: State | None, now: datetime) -> str | None:
    """REASON_* if this member counts as failing, else None.

    `unavailable` always counts. Everything else is opt-in per group, because
    `unknown` or an unchanged value is a normal state for many entities.
    """
    if state is None:
        return REASON_MISSING if group[GROUP_FAIL_MISSING] else None
    if state.state == STATE_UNAVAILABLE:
        return REASON_UNAVAILABLE
    if state.state == STATE_UNKNOWN:
        return REASON_UNKNOWN if group[GROUP_FAIL_UNKNOWN] else None
    # last_reported moves on every write, also when the value stays the same,
    # so a steady reading that keeps being confirmed is not stale; only a
    # missing report is.
    stale_after = group[GROUP_STALE_AFTER]
    if stale_after and now - state.last_reported > timedelta(seconds=stale_after):
        return REASON_STALE
    low, high = group[GROUP_MIN], group[GROUP_MAX]
    if low is not None or high is not None:
        try:
            value = float(state.state)
        except ValueError:
            return REASON_NOT_NUMERIC
        if not math.isfinite(value):
            return REASON_NOT_NUMERIC  # "nan" compares false against any bound
        # `is not None`, not truthiness: 0 is a legitimate bound and reading.
        if (low is not None and value < low) or (high is not None and value > high):
            return REASON_OUT_OF_RANGE
    return None


def threshold_reached(threshold_type: str, threshold: float, affected: int, selected: int) -> bool:
    """Inclusive: 3 of 9 with threshold 3 is reached, and so is 50 % at 50 %."""
    if affected == 0:
        return False
    if threshold_type == THRESHOLD_PERCENT:
        return selected > 0 and affected * 100 >= threshold * selected
    return affected >= threshold


def evaluate_group(
    hass: HomeAssistant, group: dict, now: datetime, *, starting: bool = False
) -> GroupHealth:
    group = with_defaults(group)
    health = GroupHealth(
        group_id=group[GROUP_ID],
        name=group.get(GROUP_NAME) or group[GROUP_ID],
        config_entry_id=group[GROUP_ENTRY],
        mode=group[GROUP_MODE],
        threshold_type=group[GROUP_THRESHOLD_TYPE],
        threshold=group[GROUP_THRESHOLD],
        health=HEALTH_STARTING,
    )
    if starting:
        return health

    registry = er.async_get(hass)
    for member in group[GROUP_MEMBERS]:
        registry_entry = resolve_member(registry, member)
        if registry_entry is not None and registry_entry.disabled_by:
            health.disabled.append(registry_entry.entity_id)
            continue
        health.selected += 1
        if registry_entry is None:
            # Removed from the registry: never comes back on its own. Counts
            # only where missing members are opted in, like a missing state.
            entity_id, state = member, None
        else:
            entity_id = registry_entry.entity_id
            state = hass.states.get(entity_id)
        if (reason := member_failure(group, state, now)) is not None:
            health.failing[entity_id] = reason

    if threshold_reached(health.threshold_type, health.threshold, health.affected, health.selected):
        health.health = HEALTH_FAILED
    elif health.failing:
        health.health = HEALTH_DEGRADED
    else:
        health.health = HEALTH_HEALTHY
    return health


def validate_group(
    hass: HomeAssistant, group: dict, others: list[dict], own_entry_id: str
) -> dict[str, str]:
    """Form errors (field -> translation key) for one group; empty when valid.

    `others` are the remaining groups, for the id uniqueness check.
    """
    errors: dict[str, str] = {}
    group = with_defaults(group)
    group_id = group.get(GROUP_ID) or ""
    if not GROUP_ID_PATTERN.match(group_id):
        errors[GROUP_ID] = "invalid_group_id"
    elif any(other.get(GROUP_ID) == group_id for other in others):
        errors[GROUP_ID] = "duplicate_group_id"

    target = hass.config_entries.async_get_entry(group.get(GROUP_ENTRY) or "")
    if target is None or target.entry_id == own_entry_id:
        errors[GROUP_ENTRY] = "unknown_entry"

    registry = er.async_get(hass)
    members = list(group.get(GROUP_MEMBERS) or [])
    resolved = [resolve_member(registry, member) for member in members]
    if not members:
        errors[GROUP_MEMBERS] = "empty_group"
    elif None in resolved:
        errors[GROUP_MEMBERS] = "unknown_member"
    elif len({entry.id for entry in resolved}) != len(resolved):
        errors[GROUP_MEMBERS] = "duplicate_member"
    elif target is not None and any(entry.config_entry_id != target.entry_id for entry in resolved):
        errors[GROUP_MEMBERS] = "foreign_member"

    threshold = group[GROUP_THRESHOLD]
    if group[GROUP_THRESHOLD_TYPE] == THRESHOLD_COUNT:
        # Disabled members never count (see evaluate_group), so they cannot reach it either.
        enabled = sum(1 for entry in resolved if entry is not None and not entry.disabled_by)
        if threshold != int(threshold) or not 1 <= threshold <= (enabled if members else 1):
            errors[GROUP_THRESHOLD] = "impossible_threshold"
    elif not 0 < threshold <= 100:
        errors[GROUP_THRESHOLD] = "impossible_threshold"

    low, high = group[GROUP_MIN], group[GROUP_MAX]
    if low is not None and high is not None and low > high:
        errors[GROUP_MAX] = "invalid_bounds"
    return errors


def normalize_group(hass: HomeAssistant, group: dict) -> dict:
    """What gets stored: defaults applied, members as registry ids."""
    group = with_defaults(group)
    registry = er.async_get(hass)
    group[GROUP_MEMBERS] = [
        entry.id if (entry := resolve_member(registry, member)) else member
        for member in group[GROUP_MEMBERS]
    ]
    if group[GROUP_THRESHOLD_TYPE] == THRESHOLD_COUNT:
        group[GROUP_THRESHOLD] = int(group[GROUP_THRESHOLD])
    return group


def member_entity_ids(hass: HomeAssistant, group: dict) -> list[str]:
    """Stored members back as entity ids, e.g. to prefill the edit form."""
    registry = er.async_get(hass)
    return [
        entry.entity_id if (entry := resolve_member(registry, member)) else member
        for member in group.get(GROUP_MEMBERS) or []
    ]
