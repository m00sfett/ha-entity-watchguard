"""Config and options flow for Entity Watchguard."""
from __future__ import annotations

import re

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import (
    AreaSelector,
    AreaSelectorConfig,
    BooleanSelector,
    ConfigEntrySelector,
    ConfigEntrySelectorConfig,
    DeviceSelector,
    DeviceSelectorConfig,
    EntitySelector,
    EntitySelectorConfig,
    LabelSelector,
    LabelSelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)
from homeassistant.util import dt as dt_util

from .const import (
    CONF_CHECK_INTERVAL,
    CONF_CONNECTIVITY_ENTITY,
    CONF_CONNECTIVITY_SCOPE,
    CONF_CONNECTIVITY_STABLE,
    CONF_EXCLUDE_AREAS,
    CONF_EXCLUDE_DEVICES,
    CONF_EXCLUDE_ENTITIES,
    CONF_EXCLUDE_ENTITY_CATEGORIES,
    CONF_EXCLUDE_INTEGRATIONS,
    CONF_EXCLUDE_LABELS,
    CONF_EXCLUDE_PATTERNS,
    CONF_GRACE_PERIOD,
    CONF_GROUP_CHECK_TIMES,
    CONF_GROUP_MAX_ATTEMPTS,
    CONF_GROUP_REARM_DELAY,
    CONF_GROUP_RECOVER_DELAY,
    CONF_GROUP_RETRY_DELAY,
    CONF_GROUP_VERIFY_DELAY,
    CONF_GROUPS,
    CONF_MAX_RECOVERY_ATTEMPTS,
    CONF_MAX_RELOADS_PER_CYCLE,
    CONF_MONITORED_DOMAINS,
    CONF_NOTIFY_DELAY,
    CONF_NOTIFY_ENABLED,
    CONF_NOTIFY_GROUPING,
    CONF_NOTIFY_SERVICE,
    CONF_RELOAD_COOLDOWN,
    CONF_REPAIRS_ENABLED,
    CONF_RETRY_INTERVAL,
    CONF_SELECT_ALL_DOMAINS,
    CONF_STAGE1_DELAY,
    CONF_STAGE1_ENABLED,
    CONF_STAGE2_DELAY,
    CONF_STAGE2_ENABLED,
    CONF_STAGE2_MIN_AFFECTED,
    CONF_STARTUP_DELAY,
    CONNECTIVITY_SCOPES,
    DEFAULT_MONITORED_DOMAINS,
    DOMAIN,
    ENTITY_CATEGORIES,
    GROUP_ENTRY,
    GROUP_FAIL_MISSING,
    GROUP_FAIL_UNKNOWN,
    GROUP_ID,
    GROUP_MAX,
    GROUP_MEMBERS,
    GROUP_MIN,
    GROUP_MODE,
    GROUP_MODES,
    GROUP_NAME,
    GROUP_OVERRIDE_HUB_GUARD,
    GROUP_STALE_AFTER,
    GROUP_THRESHOLD,
    GROUP_THRESHOLD_TYPE,
    THRESHOLD_TYPES,
    NOTIFY_GROUPINGS,
    SELECT_ALL_SKIPPED_DOMAINS,
    SUGGESTED_DOMAINS,
    effective_options,
)
from .groups import member_entity_ids, normalize_group, validate_group, with_defaults

CHECK_TIME_PATTERN = re.compile(r"^\d{2}:\d{2}$")


def _seconds(min_: int, max_: int) -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(
            min=min_, max=max_, step=10, mode=NumberSelectorMode.BOX, unit_of_measurement="s"
        )
    )


@callback
def _existing_domains(hass: HomeAssistant) -> set[str]:
    return {state.domain for state in hass.states.async_all()}


@callback
def _domains_schema(hass: HomeAssistant, selected: list[str]) -> vol.Schema:
    """Domains that exist in this instance plus the usual suspects, as checkboxes."""
    options = sorted(_existing_domains(hass) | set(SUGGESTED_DOMAINS) | set(selected))
    return vol.Schema(
        {
            vol.Required(CONF_MONITORED_DOMAINS, default=selected): SelectSelector(
                SelectSelectorConfig(options=options, multiple=True, mode=SelectSelectorMode.LIST)
            ),
            vol.Optional(CONF_SELECT_ALL_DOMAINS, default=False): BooleanSelector(),
        }
    )


@callback
def _apply_select_all(hass: HomeAssistant, user_input: dict) -> bool:
    """Handle the "select all existing domains" checkbox.

    Adds every domain that has entities here (minus helpers and the like) to
    the selection and returns True, so the form is shown again with all of
    them ticked and the user can untick single ones before saving.
    """
    if not user_input.pop(CONF_SELECT_ALL_DOMAINS, False):
        return False
    user_input[CONF_MONITORED_DOMAINS] = sorted(
        set(user_input.get(CONF_MONITORED_DOMAINS) or [])
        | (_existing_domains(hass) - SELECT_ALL_SKIPPED_DOMAINS)
    )
    return True


@callback
def _integration_selector(hass: HomeAssistant, selected: list[str]) -> SelectSelector:
    """Integrations that actually provide entities here (registry `platform`)."""
    available = {entry.platform for entry in er.async_get(hass).entities.values()}
    options = sorted(available | set(selected))
    return SelectSelector(
        SelectSelectorConfig(
            options=options, multiple=True, custom_value=True, mode=SelectSelectorMode.DROPDOWN
        )
    )


@callback
def _notify_service_selector(hass: HomeAssistant, current: str) -> SelectSelector:
    """Every notify.* service, e.g. notify.mobile_app_phone. Empty = off."""
    services = sorted(f"notify.{name}" for name in hass.services.async_services().get("notify", {}))
    options = [""] + sorted({*services, current} - {""})
    return SelectSelector(
        SelectSelectorConfig(options=options, custom_value=True, mode=SelectSelectorMode.DROPDOWN)
    )


def _validate_patterns(user_input: dict, errors: dict[str, str]) -> None:
    for pattern in user_input.get(CONF_EXCLUDE_PATTERNS) or []:
        try:
            re.compile(pattern)
        except re.error:
            errors[CONF_EXCLUDE_PATTERNS] = "invalid_pattern"
            return


def _validate_check_times(user_input: dict, errors: dict[str, str]) -> None:
    for value in user_input.get(CONF_GROUP_CHECK_TIMES) or []:
        if not CHECK_TIME_PATTERN.match(value) or dt_util.parse_time(value) is None:
            errors[CONF_GROUP_CHECK_TIMES] = "invalid_time"
            return


def _optional(key: str, value) -> vol.Optional:
    """An optional field prefilled with `value` that can still be cleared."""
    return vol.Optional(key, description={"suggested_value": value})


def _group_schema(hass: HomeAssistant, group: dict, *, with_id: bool) -> vol.Schema:
    group = with_defaults(group)
    fields: dict = {}
    if with_id:
        fields[vol.Required(GROUP_ID, default=group.get(GROUP_ID, ""))] = TextSelector()
    fields.update(
        {
            vol.Required(GROUP_NAME, default=group.get(GROUP_NAME, "")): TextSelector(),
            vol.Required(GROUP_ENTRY, default=group.get(GROUP_ENTRY, "")): ConfigEntrySelector(
                ConfigEntrySelectorConfig()
            ),
            vol.Required(
                GROUP_MEMBERS, default=member_entity_ids(hass, group)
            ): EntitySelector(EntitySelectorConfig(multiple=True)),
            vol.Required(GROUP_THRESHOLD_TYPE, default=group[GROUP_THRESHOLD_TYPE]): SelectSelector(
                SelectSelectorConfig(
                    options=THRESHOLD_TYPES,
                    translation_key=GROUP_THRESHOLD_TYPE,
                    mode=SelectSelectorMode.LIST,
                )
            ),
            vol.Required(GROUP_THRESHOLD, default=group[GROUP_THRESHOLD]): NumberSelector(
                NumberSelectorConfig(min=1, max=1000, step=1, mode=NumberSelectorMode.BOX)
            ),
            vol.Required(GROUP_MODE, default=group[GROUP_MODE]): SelectSelector(
                SelectSelectorConfig(
                    options=GROUP_MODES, translation_key=GROUP_MODE, mode=SelectSelectorMode.LIST
                )
            ),
            vol.Required(
                GROUP_OVERRIDE_HUB_GUARD, default=group[GROUP_OVERRIDE_HUB_GUARD]
            ): BooleanSelector(),
            vol.Required(GROUP_FAIL_UNKNOWN, default=group[GROUP_FAIL_UNKNOWN]): BooleanSelector(),
            vol.Required(GROUP_FAIL_MISSING, default=group[GROUP_FAIL_MISSING]): BooleanSelector(),
            vol.Required(GROUP_STALE_AFTER, default=group[GROUP_STALE_AFTER]): _seconds(0, 86400),
            _optional(GROUP_MIN, group[GROUP_MIN]): NumberSelector(
                NumberSelectorConfig(step="any", mode=NumberSelectorMode.BOX)
            ),
            _optional(GROUP_MAX, group[GROUP_MAX]): NumberSelector(
                NumberSelectorConfig(step="any", mode=NumberSelectorMode.BOX)
            ),
        }
    )
    return vol.Schema(fields)


def _group_from_input(user_input: dict, group_id: str | None = None) -> dict:
    group = dict(user_input)
    if group_id is not None:
        group[GROUP_ID] = group_id
    group[GROUP_ID] = str(group.get(GROUP_ID, "")).strip()
    # A cleared optional field is simply absent.
    group.setdefault(GROUP_MIN, None)
    group.setdefault(GROUP_MAX, None)
    return group


class EntityWatchguardConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None) -> FlowResult:
        errors: dict[str, str] = {}

        # The "select all" checkbox only fills the list and shows the form again.
        if user_input is not None and not _apply_select_all(self.hass, user_input):
            if not user_input[CONF_MONITORED_DOMAINS]:
                errors[CONF_MONITORED_DOMAINS] = "no_domains"
            else:
                return self.async_create_entry(title="Entity Watchguard", data=user_input)

        selected = (user_input or {}).get(CONF_MONITORED_DOMAINS, DEFAULT_MONITORED_DOMAINS)
        return self.async_show_form(
            step_id="user", data_schema=_domains_schema(self.hass, selected), errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry):
        return EntityWatchguardOptionsFlow()


class EntityWatchguardOptionsFlow(config_entries.OptionsFlow):
    """Everything past the domain selection lives here; defaults cover the rest."""

    async def async_step_init(self, user_input=None) -> FlowResult:
        return self.async_show_menu(
            step_id="init",
            menu_options=["domains", "timing", "recovery", "groups", "exceptions", "notifications"],
        )

    def _save(self, user_input: dict) -> FlowResult:
        # Each step edits a slice of the options; merge instead of replacing.
        return self.async_create_entry(title="", data={**self.config_entry.options, **user_input})

    @property
    def _current(self) -> dict:
        return effective_options(self.config_entry)

    async def async_step_domains(self, user_input=None) -> FlowResult:
        errors: dict[str, str] = {}
        # The "select all" checkbox only fills the list and shows the form again.
        if user_input is not None and not _apply_select_all(self.hass, user_input):
            if not user_input[CONF_MONITORED_DOMAINS]:
                errors[CONF_MONITORED_DOMAINS] = "no_domains"
            else:
                return self._save(user_input)

        selected = (
            user_input[CONF_MONITORED_DOMAINS]
            if user_input is not None
            else list(self._current[CONF_MONITORED_DOMAINS])
        )
        return self.async_show_form(
            step_id="domains", data_schema=_domains_schema(self.hass, selected), errors=errors
        )

    async def async_step_timing(self, user_input=None) -> FlowResult:
        if user_input is not None:
            return self._save(user_input)

        current = self._current
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_STARTUP_DELAY, default=current[CONF_STARTUP_DELAY]
                ): _seconds(0, 3600),
                vol.Required(
                    CONF_CHECK_INTERVAL, default=current[CONF_CHECK_INTERVAL]
                ): _seconds(10, 3600),
                vol.Required(
                    CONF_GRACE_PERIOD, default=current[CONF_GRACE_PERIOD]
                ): _seconds(0, 3600),
            }
        )
        return self.async_show_form(step_id="timing", data_schema=schema)

    async def async_step_recovery(self, user_input=None) -> FlowResult:
        if user_input is not None:
            return self._save(user_input)

        current = self._current
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_STAGE1_ENABLED, default=current[CONF_STAGE1_ENABLED]
                ): BooleanSelector(),
                vol.Required(
                    CONF_STAGE1_DELAY, default=current[CONF_STAGE1_DELAY]
                ): _seconds(30, 86400),
                vol.Required(
                    CONF_STAGE2_ENABLED, default=current[CONF_STAGE2_ENABLED]
                ): BooleanSelector(),
                vol.Required(
                    CONF_STAGE2_DELAY, default=current[CONF_STAGE2_DELAY]
                ): _seconds(60, 86400),
                vol.Required(
                    CONF_RELOAD_COOLDOWN, default=current[CONF_RELOAD_COOLDOWN]
                ): _seconds(60, 86400),
                vol.Required(
                    CONF_MAX_RELOADS_PER_CYCLE, default=current[CONF_MAX_RELOADS_PER_CYCLE]
                ): NumberSelector(
                    NumberSelectorConfig(min=1, max=20, step=1, mode=NumberSelectorMode.BOX)
                ),
                vol.Required(
                    CONF_STAGE2_MIN_AFFECTED, default=current[CONF_STAGE2_MIN_AFFECTED]
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=0, max=100, step=5, mode=NumberSelectorMode.SLIDER,
                        unit_of_measurement="%",
                    )
                ),
                vol.Required(
                    CONF_RETRY_INTERVAL, default=current[CONF_RETRY_INTERVAL]
                ): _seconds(0, 86400),
                vol.Required(
                    CONF_MAX_RECOVERY_ATTEMPTS, default=current[CONF_MAX_RECOVERY_ATTEMPTS]
                ): NumberSelector(
                    NumberSelectorConfig(min=0, max=20, step=1, mode=NumberSelectorMode.BOX)
                ),
            }
        )
        return self.async_show_form(step_id="recovery", data_schema=schema)

    async def async_step_exceptions(self, user_input=None) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            _validate_patterns(user_input, errors)
            if not errors:
                return self._save(user_input)

        current = self._current
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_EXCLUDE_LABELS, default=list(current[CONF_EXCLUDE_LABELS])
                ): LabelSelector(LabelSelectorConfig(multiple=True)),
                vol.Optional(
                    CONF_EXCLUDE_ENTITIES, default=list(current[CONF_EXCLUDE_ENTITIES])
                ): EntitySelector(
                    EntitySelectorConfig(
                        multiple=True, domain=list(current[CONF_MONITORED_DOMAINS])
                    )
                ),
                vol.Optional(
                    CONF_EXCLUDE_DEVICES, default=list(current[CONF_EXCLUDE_DEVICES])
                ): DeviceSelector(DeviceSelectorConfig(multiple=True)),
                vol.Optional(
                    CONF_EXCLUDE_AREAS, default=list(current[CONF_EXCLUDE_AREAS])
                ): AreaSelector(AreaSelectorConfig(multiple=True)),
                vol.Optional(
                    CONF_EXCLUDE_INTEGRATIONS,
                    default=list(current[CONF_EXCLUDE_INTEGRATIONS]),
                ): _integration_selector(self.hass, list(current[CONF_EXCLUDE_INTEGRATIONS])),
                vol.Optional(
                    CONF_EXCLUDE_ENTITY_CATEGORIES,
                    default=list(current[CONF_EXCLUDE_ENTITY_CATEGORIES]),
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=ENTITY_CATEGORIES,
                        multiple=True,
                        translation_key=CONF_EXCLUDE_ENTITY_CATEGORIES,
                        mode=SelectSelectorMode.LIST,
                    )
                ),
                vol.Optional(
                    CONF_EXCLUDE_PATTERNS, default=list(current[CONF_EXCLUDE_PATTERNS])
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=list(current[CONF_EXCLUDE_PATTERNS]),
                        multiple=True,
                        custom_value=True,
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
            }
        )
        return self.async_show_form(step_id="exceptions", data_schema=schema, errors=errors)

    async def async_step_notifications(self, user_input=None) -> FlowResult:
        if user_input is not None:
            return self._save(user_input)

        current = self._current
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_NOTIFY_ENABLED, default=current[CONF_NOTIFY_ENABLED]
                ): BooleanSelector(),
                vol.Required(
                    CONF_REPAIRS_ENABLED, default=current[CONF_REPAIRS_ENABLED]
                ): BooleanSelector(),
                vol.Required(
                    CONF_NOTIFY_DELAY, default=current[CONF_NOTIFY_DELAY]
                ): _seconds(0, 86400),
                vol.Required(
                    CONF_NOTIFY_GROUPING, default=current[CONF_NOTIFY_GROUPING]
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=NOTIFY_GROUPINGS,
                        translation_key=CONF_NOTIFY_GROUPING,
                        mode=SelectSelectorMode.LIST,
                    )
                ),
                vol.Optional(
                    CONF_NOTIFY_SERVICE, default=current[CONF_NOTIFY_SERVICE]
                ): _notify_service_selector(self.hass, current[CONF_NOTIFY_SERVICE]),
            }
        )
        return self.async_show_form(step_id="notifications", data_schema=schema)

    # --- health groups ---------------------------------------------------
    @property
    def _groups(self) -> list[dict]:
        return list(self._current[CONF_GROUPS])

    async def async_step_groups(self, user_input=None) -> FlowResult:
        options = ["group_add", "group_settings"]
        if self._groups:
            options[1:1] = ["group_edit", "group_remove"]
        return self.async_show_menu(step_id="groups", menu_options=options)

    def _save_group(self, group: dict, replace: str | None = None) -> FlowResult:
        groups = [item for item in self._groups if item[GROUP_ID] != replace]
        groups.append(normalize_group(self.hass, group))
        return self._save({CONF_GROUPS: groups})

    async def async_step_group_add(self, user_input=None) -> FlowResult:
        errors: dict[str, str] = {}
        group: dict = {}
        if user_input is not None:
            group = _group_from_input(user_input)
            errors = validate_group(self.hass, group, self._groups, self.config_entry.entry_id)
            if not errors:
                return self._save_group(group)
        return self.async_show_form(
            step_id="group_add",
            data_schema=_group_schema(self.hass, group, with_id=True),
            errors=errors,
        )

    async def async_step_group_edit(self, user_input=None) -> FlowResult:
        if user_input is not None:
            self._editing = user_input[GROUP_ID]
            return await self.async_step_group_change()
        return self.async_show_form(
            step_id="group_edit",
            data_schema=vol.Schema({vol.Required(GROUP_ID): self._group_picker(multiple=False)}),
        )

    async def async_step_group_change(self, user_input=None) -> FlowResult:
        group_id = self._editing
        current = next(item for item in self._groups if item[GROUP_ID] == group_id)
        errors: dict[str, str] = {}
        group = current
        if user_input is not None:
            group = _group_from_input(user_input, group_id)
            others = [item for item in self._groups if item[GROUP_ID] != group_id]
            errors = validate_group(self.hass, group, others, self.config_entry.entry_id)
            if not errors:
                return self._save_group(group, replace=group_id)
        return self.async_show_form(
            step_id="group_change",
            data_schema=_group_schema(self.hass, group, with_id=False),
            errors=errors,
            description_placeholders={"group_id": group_id},
        )

    async def async_step_group_remove(self, user_input=None) -> FlowResult:
        if user_input is not None:
            remove = set(user_input[GROUP_ID])
            return self._save(
                {CONF_GROUPS: [item for item in self._groups if item[GROUP_ID] not in remove]}
            )
        return self.async_show_form(
            step_id="group_remove",
            data_schema=vol.Schema({vol.Required(GROUP_ID): self._group_picker(multiple=True)}),
        )

    def _group_picker(self, *, multiple: bool) -> SelectSelector:
        return SelectSelector(
            SelectSelectorConfig(
                options=[
                    {"value": item[GROUP_ID], "label": item.get(GROUP_NAME) or item[GROUP_ID]}
                    for item in self._groups
                ],
                multiple=multiple,
                mode=SelectSelectorMode.LIST,
            )
        )

    async def async_step_group_settings(self, user_input=None) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            _validate_check_times(user_input, errors)
            signal = user_input.get(CONF_CONNECTIVITY_ENTITY)
            registry_entry = er.async_get(self.hass).async_get(signal) if signal else None
            if registry_entry and registry_entry.config_entry_id == self.config_entry.entry_id:
                # Our own problem sensor is off while all is well: every reload would wait.
                errors[CONF_CONNECTIVITY_ENTITY] = "own_entity"
            if not errors:
                user_input.setdefault(CONF_CONNECTIVITY_ENTITY, "")
                return self._save(user_input)

        current = self._current
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_GROUP_RECOVER_DELAY, default=current[CONF_GROUP_RECOVER_DELAY]
                ): _seconds(0, 86400),
                vol.Required(
                    CONF_GROUP_VERIFY_DELAY, default=current[CONF_GROUP_VERIFY_DELAY]
                ): _seconds(30, 3600),
                vol.Required(
                    CONF_GROUP_RETRY_DELAY, default=current[CONF_GROUP_RETRY_DELAY]
                ): _seconds(60, 86400),
                vol.Required(
                    CONF_GROUP_MAX_ATTEMPTS, default=current[CONF_GROUP_MAX_ATTEMPTS]
                ): NumberSelector(
                    NumberSelectorConfig(min=1, max=10, step=1, mode=NumberSelectorMode.BOX)
                ),
                vol.Required(
                    CONF_GROUP_REARM_DELAY, default=current[CONF_GROUP_REARM_DELAY]
                ): _seconds(0, 86400),
                vol.Optional(
                    CONF_GROUP_CHECK_TIMES, default=list(current[CONF_GROUP_CHECK_TIMES])
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=list(current[CONF_GROUP_CHECK_TIMES]),
                        multiple=True,
                        custom_value=True,
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                _optional(
                    CONF_CONNECTIVITY_ENTITY, current[CONF_CONNECTIVITY_ENTITY] or None
                ): EntitySelector(EntitySelectorConfig(domain="binary_sensor")),
                vol.Required(
                    CONF_CONNECTIVITY_STABLE, default=current[CONF_CONNECTIVITY_STABLE]
                ): _seconds(0, 3600),
                vol.Required(
                    CONF_CONNECTIVITY_SCOPE, default=current[CONF_CONNECTIVITY_SCOPE]
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=CONNECTIVITY_SCOPES,
                        translation_key=CONF_CONNECTIVITY_SCOPE,
                        mode=SelectSelectorMode.LIST,
                    )
                ),
            }
        )
        return self.async_show_form(step_id="group_settings", data_schema=schema, errors=errors)
