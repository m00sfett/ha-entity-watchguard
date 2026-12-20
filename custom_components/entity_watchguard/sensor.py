"""Sensors: unavailable entities and devices, last recovery attempt."""
from __future__ import annotations

from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import (
    BLOCK_REPORT_ONLY,
    CONF_GROUP_MAX_ATTEMPTS,
    DOMAIN,
    GROUP_NAME,
    HEALTH_STATES,
    MAX_LISTED,
    MODE_RECOVER,
    MODE_REPORT,
    PHASE_IDLE,
)
from .coordinator import DeviceReport, DomainReport, WatchguardCoordinator
from .entity import WatchguardEntity, pretty_domain


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: WatchguardCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            WatchguardTotalSensor(coordinator, entry),
            WatchguardDeviceSensor(coordinator, entry),
            WatchguardLastRecoverySensor(coordinator, entry),
            *(
                WatchguardDomainCountSensor(coordinator, entry, domain)
                for domain in coordinator.monitored_domains
            ),
            *(
                WatchguardGroupSensor(coordinator, entry, group_id)
                for group_id in coordinator.groups
            ),
        ]
    )


class WatchguardTotalSensor(WatchguardEntity, SensorEntity):
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "entities"
    _attr_icon = "mdi:link-variant-off"

    def __init__(self, coordinator: WatchguardCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_total_unavailable"
        self._attr_name = "Unavailable entities"

    @property
    def native_value(self) -> int:
        return self.coordinator.data["total"] if self.coordinator.data else 0

    @property
    def extra_state_attributes(self) -> dict:
        if not self.coordinator.data:
            return {}
        domains: dict[str, DomainReport] = self.coordinator.data["domains"]
        return {
            "warming_up": self.coordinator.data["warming_up"],
            "per_domain": {domain: report.count for domain, report in domains.items()},
        }


class WatchguardDomainCountSensor(WatchguardEntity, SensorEntity):
    """Number of unavailable entities in one domain.

    The per-domain binary sensor only says OK/Problem; this one shows how many,
    straight in the state, for tiles, history graphs and long-term statistics.
    Disabled by default — with many watched domains it would add a lot of
    entities that most people never look at.
    """

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "entities"
    _attr_icon = "mdi:link-variant-off"
    _attr_entity_registry_enabled_default = False

    def __init__(
        self, coordinator: WatchguardCoordinator, entry: ConfigEntry, domain: str
    ) -> None:
        super().__init__(coordinator, entry)
        self._domain = domain
        self._attr_unique_id = f"{entry.entry_id}_{domain}_unavailable"
        self._attr_name = f"{pretty_domain(domain)} unavailable"

    @property
    def native_value(self) -> int:
        report = (self.coordinator.data or {}).get("domains", {}).get(self._domain)
        return report.count if report else 0

    @property
    def extra_state_attributes(self) -> dict:
        return {"domain": self._domain, "warming_up": self._warming_up}


class WatchguardDeviceSensor(WatchguardEntity, SensorEntity):
    """Devices with at least one unavailable entity.

    A dead Shelly takes a dozen entities with it; counting devices tells how
    much hardware is actually affected.
    """

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "devices"
    _attr_icon = "mdi:devices"
    _unrecorded_attributes = frozenset(
        {"unavailable_devices", "fully_unavailable_devices", "details"}
    )

    def __init__(self, coordinator: WatchguardCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_unavailable_devices"
        self._attr_name = "Unavailable devices"

    @property
    def _devices(self) -> list[DeviceReport]:
        return (self.coordinator.data or {}).get("devices", [])

    @property
    def native_value(self) -> int:
        return len(self._devices)

    @property
    def extra_state_attributes(self) -> dict:
        if not self.coordinator.data:
            return {}
        devices = self._devices
        return {
            "warming_up": self.coordinator.data["warming_up"],
            "unavailable_devices": [device.name for device in devices[:MAX_LISTED]],
            "fully_unavailable": sum(1 for device in devices if device.fully_unavailable),
            "fully_unavailable_devices": [
                device.name for device in devices if device.fully_unavailable
            ][:MAX_LISTED],
            "entities_without_device": self.coordinator.data.get("entities_without_device", 0),
            "details": [
                {
                    "device_id": device.device_id,
                    "name": device.name,
                    "count": len(device.entity_ids),
                    "entity_ids": device.entity_ids[:MAX_LISTED],
                    "since": dt_util.as_local(device.since).isoformat() if device.since else None,
                    "given_up": device.given_up,
                    "fully_unavailable": device.fully_unavailable,
                }
                for device in devices[:MAX_LISTED]
            ],
            "truncated": len(devices) > MAX_LISTED,
        }


class WatchguardLastRecoverySensor(WatchguardEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:restart"

    def __init__(self, coordinator: WatchguardCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_last_recovery"
        self._attr_name = "Last recovery attempt"

    @property
    def native_value(self) -> datetime | None:
        return self.coordinator.last_recovery


class WatchguardGroupSensor(WatchguardEntity, SensorEntity):
    """Health of one group, with what its incident is doing and why.

    State is healthy / degraded / failed / starting. The attributes carry the
    numbers behind it (affected of selected, threshold) and the recovery
    status: phase, attempts, next check, and the reason a due reload waits.
    """

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = HEALTH_STATES
    _attr_icon = "mdi:heart-pulse"
    _attr_translation_key = "group_health"
    _unrecorded_attributes = frozenset({"failing", "disabled_members", "next_check"})

    def __init__(
        self, coordinator: WatchguardCoordinator, entry: ConfigEntry, group_id: str
    ) -> None:
        super().__init__(coordinator, entry)
        self._group_id = group_id
        self._attr_unique_id = f"{entry.entry_id}__group_{group_id}"
        self._attr_name = coordinator.groups[group_id].get(GROUP_NAME) or group_id

    @property
    def _health(self):
        return self.coordinator.group_health.get(self._group_id)

    @property
    def native_value(self) -> str | None:
        return self._health.health if self._health else None

    @property
    def extra_state_attributes(self) -> dict:
        health = self._health
        if health is None:
            return {}
        incident = self.coordinator.incidents.get(health.config_entry_id)
        mine = (
            incident is not None
            and health.mode == MODE_RECOVER
            and self._group_id in incident.group_ids
        )

        def local(value):
            return dt_util.as_local(value).isoformat() if value else None

        return {
            "group_id": self._group_id,
            "config_entry_id": health.config_entry_id,
            "mode": health.mode,
            "selected": health.selected,
            "affected": health.affected,
            "threshold": health.threshold,
            "threshold_type": health.threshold_type,
            "reason": health.reason,
            "failing": [
                {"entity_id": entity_id, "reason": reason}
                for entity_id, reason in sorted(health.failing.items())[:MAX_LISTED]
            ],
            "disabled_members": health.disabled[:MAX_LISTED],
            "phase": incident.phase if mine else PHASE_IDLE,
            "attempts": incident.attempts if mine else 0,
            "max_attempts": self.coordinator.options[CONF_GROUP_MAX_ATTEMPTS],
            "next_check": local(incident.next_check) if mine else None,
            "last_outcome": incident.last_outcome if mine else None,
            "last_error": incident.last_error if mine else None,
            "blocked": (
                BLOCK_REPORT_ONLY
                if health.mode == MODE_REPORT and health.failing
                else incident.blocked if mine else None
            ),
        }
