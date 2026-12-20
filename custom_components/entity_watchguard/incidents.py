"""Group-triggered recovery: one incident per target config entry.

Several groups can point at the same integration, and the legacy stage 2 can
reload it too. The incident is the one owner of reload decisions for its
entry while it exists:

    grace ──reload──▶ verifying ──still failed──▶ retry_wait ──reload──▶ …
      │                   │                                    │
      │ below threshold   │ below threshold                    │ attempts used up
      ▼                   ▼                                    ▼
    (gone)            rearming ──stable long enough──▶ (gone)  exhausted

The attempt counter is saved before every reload, so neither a restart nor a
reload that raises gives the budget back. After a recovery (or exhaustion)
the groups have to stay below their threshold for the re-arm window before
a new incident may start; failing again inside it continues the old one.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime

from homeassistant.util import dt as dt_util

from .const import (
    PHASE_EXHAUSTED,
    PHASE_GRACE,
    PHASE_REARMING,
    PHASE_RETRY_WAIT,
    PHASE_VERIFYING,
)

STORAGE_VERSION = 1
_DATETIME_FIELDS = ("started", "next_check", "last_attempt", "stable_since")
_PHASES = (PHASE_GRACE, PHASE_VERIFYING, PHASE_RETRY_WAIT, PHASE_EXHAUSTED, PHASE_REARMING)
# Phases that act at next_check; without one they would never move on.
_SCHEDULED_PHASES = (PHASE_GRACE, PHASE_VERIFYING, PHASE_RETRY_WAIT)


@dataclass(slots=True)
class Incident:
    config_entry_id: str
    group_ids: list[str]
    started: datetime
    phase: str = PHASE_GRACE
    next_check: datetime | None = None
    attempts: int = 0
    last_attempt: datetime | None = None
    last_outcome: str | None = None
    last_error: str | None = None
    # Why the last due reload did not happen (BLOCK_*), None once it did.
    blocked: str | None = None
    stable_since: datetime | None = None
    notified: bool = False
    notify_failures: int = 0
    # The reload this incident is waiting for; a late result of an older one is ignored.
    operation_id: str | None = None
    # entity_id -> reason, as of the last evaluation; for events and the UI.
    failing: dict[str, str] = field(default_factory=dict)

    def as_dict(self) -> dict:
        data = asdict(self)
        for key in _DATETIME_FIELDS:
            if data[key] is not None:
                data[key] = data[key].isoformat()
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Incident":
        """Raise TypeError/ValueError for anything a scan could trip over later."""
        data = dict(data)
        for key in _DATETIME_FIELDS:
            if data.get(key) is not None:
                parsed = dt_util.parse_datetime(str(data[key]))
                if parsed is None or parsed.tzinfo is None:
                    raise ValueError(f"invalid {key}: {data[key]!r}")
                data[key] = parsed
        known = set(cls.__dataclass_fields__)
        incident = cls(**{key: value for key, value in data.items() if key in known})
        if not isinstance(incident.config_entry_id, str) or not isinstance(
            incident.group_ids, list
        ) or not isinstance(incident.started, datetime):
            raise TypeError("config_entry_id, group_ids and started are required")
        if incident.phase not in _PHASES:
            raise ValueError(f"unknown phase {incident.phase!r}")
        if incident.phase in _SCHEDULED_PHASES and incident.next_check is None:
            raise ValueError(f"phase {incident.phase} without next_check")
        return incident


def load_incidents(stored: dict | None) -> dict[str, Incident]:
    incidents: dict[str, Incident] = {}
    records = stored.get("incidents") if isinstance(stored, dict) else None
    for data in records if isinstance(records, list) else []:
        try:
            incident = Incident.from_dict(data)
        except (TypeError, ValueError):
            continue  # a corrupt record must not block setup
        incidents[incident.config_entry_id] = incident
    return incidents


def dump_incidents(incidents: dict[str, Incident]) -> dict:
    return {"incidents": [incident.as_dict() for incident in incidents.values()]}
