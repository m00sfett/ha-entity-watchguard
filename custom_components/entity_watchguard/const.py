"""Constants for the Entity Watchguard integration."""
from __future__ import annotations

DOMAIN = "entity_watchguard"

# --- config/option keys -------------------------------------------------
CONF_MONITORED_DOMAINS = "monitored_domains"
CONF_STARTUP_DELAY = "startup_delay"
CONF_CHECK_INTERVAL = "check_interval"
CONF_GRACE_PERIOD = "grace_period"

CONF_STAGE1_ENABLED = "recover_stage1_enabled"
CONF_STAGE1_DELAY = "recover_stage1_delay"
CONF_STAGE2_ENABLED = "recover_stage2_enabled"
CONF_STAGE2_DELAY = "recover_stage2_delay"
CONF_RELOAD_COOLDOWN = "reload_cooldown"
CONF_MAX_RELOADS_PER_CYCLE = "max_reloads_per_cycle"
CONF_RETRY_INTERVAL = "retry_interval"
CONF_STAGE2_MIN_AFFECTED = "stage2_min_affected"
CONF_MAX_RECOVERY_ATTEMPTS = "max_recovery_attempts"

CONF_NOTIFY_ENABLED = "notify_enabled"
CONF_NOTIFY_DELAY = "notify_delay"
CONF_REPAIRS_ENABLED = "repairs_enabled"
CONF_NOTIFY_SERVICE = "notify_service"
CONF_NOTIFY_GROUPING = "notify_grouping"

CONF_EXCLUDE_LABELS = "exclude_labels"
CONF_EXCLUDE_ENTITIES = "exclude_entities"
CONF_EXCLUDE_PATTERNS = "exclude_patterns"
CONF_EXCLUDE_DEVICES = "exclude_devices"
CONF_EXCLUDE_AREAS = "exclude_areas"
CONF_EXCLUDE_INTEGRATIONS = "exclude_integrations"
CONF_EXCLUDE_ENTITY_CATEGORIES = "exclude_entity_categories"

# --- health groups ------------------------------------------------------
# A list of group dicts in entry.options; see groups.py for the model.
CONF_GROUPS = "health_groups"
GROUP_ID = "id"
GROUP_NAME = "name"
GROUP_ENTRY = "config_entry_id"
GROUP_MEMBERS = "entities"
GROUP_THRESHOLD_TYPE = "threshold_type"
GROUP_THRESHOLD = "threshold"
GROUP_MODE = "mode"
GROUP_FAIL_UNKNOWN = "fail_unknown"
GROUP_FAIL_MISSING = "fail_missing"
GROUP_STALE_AFTER = "stale_after"
GROUP_MIN = "min_value"
GROUP_MAX = "max_value"
GROUP_OVERRIDE_HUB_GUARD = "override_hub_guard"

THRESHOLD_COUNT = "count"
THRESHOLD_PERCENT = "percent"
THRESHOLD_TYPES = [THRESHOLD_COUNT, THRESHOLD_PERCENT]
# New groups only report; reloading their entry is an explicit opt-in.
MODE_REPORT = "report"
MODE_RECOVER = "recover"
GROUP_MODES = [MODE_REPORT, MODE_RECOVER]

GROUP_DEFAULTS: dict[str, object] = {
    GROUP_THRESHOLD_TYPE: THRESHOLD_COUNT,
    GROUP_THRESHOLD: 1,
    GROUP_MODE: MODE_REPORT,
    GROUP_FAIL_UNKNOWN: False,
    GROUP_FAIL_MISSING: False,
    GROUP_STALE_AFTER: 0,
    GROUP_MIN: None,
    GROUP_MAX: None,
    GROUP_OVERRIDE_HUB_GUARD: False,
}

HEALTH_STARTING = "starting"
HEALTH_HEALTHY = "healthy"
HEALTH_DEGRADED = "degraded"  # some members failing, below the threshold
HEALTH_FAILED = "failed"  # threshold reached
HEALTH_STATES = [HEALTH_STARTING, HEALTH_HEALTHY, HEALTH_DEGRADED, HEALTH_FAILED]

# Why a single member counts as failing.
REASON_UNAVAILABLE = "unavailable"
REASON_UNKNOWN = "unknown"
REASON_MISSING = "missing"
REASON_STALE = "stale"
REASON_OUT_OF_RANGE = "out_of_range"
REASON_NOT_NUMERIC = "not_numeric"

# Group-triggered recovery, shared by all groups of a config entry. The
# defaults follow the reference incident: wait 10 min, verify after 2 min,
# retry after another 10 min, two attempts, 10 stable minutes to re-arm.
CONF_GROUP_RECOVER_DELAY = "group_recover_delay"
CONF_GROUP_VERIFY_DELAY = "group_verify_delay"
CONF_GROUP_RETRY_DELAY = "group_retry_delay"
CONF_GROUP_MAX_ATTEMPTS = "group_max_attempts"
CONF_GROUP_REARM_DELAY = "group_rearm_delay"
# Extra scans at fixed local times ("HH:MM"), e.g. right before a heating
# schedule starts.
CONF_GROUP_CHECK_TIMES = "group_check_times"

# Shared outages: while this binary sensor is off (or has been on for less
# than the stable window), automatic reloads wait without using attempts.
CONF_CONNECTIVITY_ENTITY = "connectivity_entity"
CONF_CONNECTIVITY_STABLE = "connectivity_stable"
CONF_CONNECTIVITY_SCOPE = "connectivity_scope"
SCOPE_CLOUD = "cloud"  # only integrations that aren't local_*
SCOPE_ALL = "all"
CONNECTIVITY_SCOPES = [SCOPE_CLOUD, SCOPE_ALL]

# Incident phases (one incident per target config entry).
PHASE_IDLE = "idle"
PHASE_GRACE = "grace"
PHASE_VERIFYING = "verifying"
PHASE_RETRY_WAIT = "retry_wait"
PHASE_EXHAUSTED = "exhausted"
PHASE_REARMING = "rearming"

OUTCOME_RECOVERED = "recovered"
OUTCOME_PARTIAL = "partial"  # below the threshold, but not all members back
OUTCOME_FAILED = "failed"
OUTCOME_SELF_HEALED = "self_healed"  # recovered before any reload

# Why a due reload did not happen (yet). None of these use an attempt.
BLOCK_REPORT_ONLY = "report_only"
BLOCK_OFFLINE = "offline"
BLOCK_RECONNECTING = "reconnecting"
BLOCK_HUB_GUARD = "hub_guard"
BLOCK_RELOAD_RUNNING = "reload_running"
BLOCK_COOLDOWN = "cooldown"
BLOCK_QUEUED = "queued"
BLOCK_ENTRY_UNAVAILABLE = "entry_unavailable"

# Home Assistant's two entity categories (EntityCategory values); primary
# entities have none. Diagnostic ones (signal strength, firmware update, last
# seen) tend to drop out without the device having a problem.
ENTITY_CATEGORIES = ["config", "diagnostic"]

# --- defaults -----------------------------------------------------------
DEFAULT_MONITORED_DOMAINS = [
    "light",
    "switch",
    "sensor",
    "binary_sensor",
    "climate",
    "lock",
    "camera",
    "alarm_control_panel",
]

# Domains offered in the picker even when no entity of that domain exists yet.
SUGGESTED_DOMAINS = sorted(
    set(DEFAULT_MONITORED_DOMAINS)
    | {
        "button",
        "cover",
        "device_tracker",
        "fan",
        "humidifier",
        "media_player",
        "number",
        "select",
        "siren",
        "text",
        "update",
        "vacuum",
        "valve",
        "water_heater",
    }
)

# Form-only checkbox in the domain steps; never stored in the entry.
CONF_SELECT_ALL_DOMAINS = "select_all_domains"

# Left out by "select all existing domains": helpers, automations and other
# entities that don't belong to a device and don't go unavailable on their
# own, or that duplicate their members (group). Still selectable by hand.
SELECT_ALL_SKIPPED_DOMAINS = frozenset(
    {
        "automation",
        "conversation",
        "counter",
        "event",
        "group",
        "input_boolean",
        "input_button",
        "input_datetime",
        "input_number",
        "input_select",
        "input_text",
        "person",
        "scene",
        "schedule",
        "script",
        "stt",
        "sun",
        "tag",
        "timer",
        "tts",
        "update",
        "wake_word",
        "zone",
    }
)

DEFAULT_STARTUP_DELAY = 300
DEFAULT_CHECK_INTERVAL = 60
DEFAULT_GRACE_PERIOD = 120

DEFAULT_STAGE1_ENABLED = True
DEFAULT_STAGE1_DELAY = 300
DEFAULT_STAGE2_ENABLED = False
DEFAULT_STAGE2_DELAY = 900
DEFAULT_RELOAD_COOLDOWN = 3600
DEFAULT_MAX_RELOADS_PER_CYCLE = 3
DEFAULT_RETRY_INTERVAL = 3600
# Percent of a config entry's entities that must be unavailable before stage 2
# reloads it. Keeps a single dead MQTT sensor from restarting the whole broker;
# 0 disables the check.
DEFAULT_STAGE2_MIN_AFFECTED = 50
# 0 = keep retrying forever
DEFAULT_MAX_RECOVERY_ATTEMPTS = 3

DEFAULT_GROUP_RECOVER_DELAY = 600
DEFAULT_GROUP_VERIFY_DELAY = 120
DEFAULT_GROUP_RETRY_DELAY = 600
DEFAULT_GROUP_MAX_ATTEMPTS = 2
DEFAULT_GROUP_REARM_DELAY = 600
DEFAULT_CONNECTIVITY_STABLE = 300

DEFAULT_NOTIFY_ENABLED = True
DEFAULT_NOTIFY_DELAY = 900
DEFAULT_REPAIRS_ENABLED = True
DEFAULT_NOTIFY_SERVICE = ""

# What the persistent notification and the notify service report: per domain
# (every unavailable entity), per device (only devices that are completely
# down, plus entities without a device), or both. Repair issues stay per domain.
NOTIFY_GROUPING_DOMAIN = "domain"
NOTIFY_GROUPING_DEVICE = "device"
NOTIFY_GROUPING_BOTH = "both"
NOTIFY_GROUPINGS = [NOTIFY_GROUPING_DOMAIN, NOTIFY_GROUPING_DEVICE, NOTIFY_GROUPING_BOTH]
DEFAULT_NOTIFY_GROUPING = NOTIFY_GROUPING_DOMAIN

# Deliberately empty: label names are per-instance, so guessing "offline" here
# would silently hide entities in setups that use that label for something else.
DEFAULT_EXCLUDE_LABELS: list[str] = []

# --- service names ------------------------------------------------------
SERVICE_RECOVER_NOW = "recover_now"
SERVICE_CLEAR_NOTIFICATIONS = "clear_notifications"

ATTR_DOMAIN = "domain"
ATTR_ESCALATE = "escalate"

# --- events -------------------------------------------------------------
# Fired on the HA event bus so recovery history can be recorded and charted
# with standard tools, independent of the (short-lived) outage records.
EVENT_RECOVERY_ATTEMPT = f"{DOMAIN}_recovery_attempt"
EVENT_RECOVERY_RESULT = f"{DOMAIN}_recovery_result"
EVENT_ENTITY_RECOVERED = f"{DOMAIN}_entity_recovered"
# Every phase change of a group incident, with the failing members.
EVENT_GROUP_INCIDENT = f"{DOMAIN}_group_incident"

TRIGGER_AUTOMATIC = "automatic"
TRIGGER_MANUAL = "manual"
TRIGGER_GROUP = "group"

RESULT_SUCCESS = "success"
RESULT_FAILED = "failed"

# --- misc ---------------------------------------------------------------
NOTIFICATION_ID_PREFIX = f"{DOMAIN}_"
# The double underscore keeps it apart from the per-domain ids above.
DEVICE_NOTIFICATION_ID = f"{DOMAIN}__devices"

# A single integration going down can take hundreds of entities with it, and
# the full list would otherwise be written to the state machine (and the
# database) on every scan. Cap what's exposed; `count` stays exact.
MAX_LISTED = 50

DEFAULTS: dict[str, object] = {
    CONF_MONITORED_DOMAINS: DEFAULT_MONITORED_DOMAINS,
    CONF_STARTUP_DELAY: DEFAULT_STARTUP_DELAY,
    CONF_CHECK_INTERVAL: DEFAULT_CHECK_INTERVAL,
    CONF_GRACE_PERIOD: DEFAULT_GRACE_PERIOD,
    CONF_STAGE1_ENABLED: DEFAULT_STAGE1_ENABLED,
    CONF_STAGE1_DELAY: DEFAULT_STAGE1_DELAY,
    CONF_STAGE2_ENABLED: DEFAULT_STAGE2_ENABLED,
    CONF_STAGE2_DELAY: DEFAULT_STAGE2_DELAY,
    CONF_RELOAD_COOLDOWN: DEFAULT_RELOAD_COOLDOWN,
    CONF_MAX_RELOADS_PER_CYCLE: DEFAULT_MAX_RELOADS_PER_CYCLE,
    CONF_RETRY_INTERVAL: DEFAULT_RETRY_INTERVAL,
    CONF_STAGE2_MIN_AFFECTED: DEFAULT_STAGE2_MIN_AFFECTED,
    CONF_MAX_RECOVERY_ATTEMPTS: DEFAULT_MAX_RECOVERY_ATTEMPTS,
    CONF_NOTIFY_ENABLED: DEFAULT_NOTIFY_ENABLED,
    CONF_NOTIFY_DELAY: DEFAULT_NOTIFY_DELAY,
    CONF_REPAIRS_ENABLED: DEFAULT_REPAIRS_ENABLED,
    CONF_NOTIFY_SERVICE: DEFAULT_NOTIFY_SERVICE,
    CONF_NOTIFY_GROUPING: DEFAULT_NOTIFY_GROUPING,
    CONF_EXCLUDE_LABELS: DEFAULT_EXCLUDE_LABELS,
    CONF_EXCLUDE_ENTITIES: [],
    CONF_EXCLUDE_PATTERNS: [],
    CONF_EXCLUDE_DEVICES: [],
    CONF_EXCLUDE_AREAS: [],
    CONF_EXCLUDE_INTEGRATIONS: [],
    CONF_EXCLUDE_ENTITY_CATEGORIES: [],
    CONF_GROUPS: [],
    CONF_GROUP_RECOVER_DELAY: DEFAULT_GROUP_RECOVER_DELAY,
    CONF_GROUP_VERIFY_DELAY: DEFAULT_GROUP_VERIFY_DELAY,
    CONF_GROUP_RETRY_DELAY: DEFAULT_GROUP_RETRY_DELAY,
    CONF_GROUP_MAX_ATTEMPTS: DEFAULT_GROUP_MAX_ATTEMPTS,
    CONF_GROUP_REARM_DELAY: DEFAULT_GROUP_REARM_DELAY,
    CONF_GROUP_CHECK_TIMES: [],
    CONF_CONNECTIVITY_ENTITY: "",
    CONF_CONNECTIVITY_STABLE: DEFAULT_CONNECTIVITY_STABLE,
    CONF_CONNECTIVITY_SCOPE: SCOPE_CLOUD,
}


def effective_options(entry) -> dict:
    """Merged view of defaults, entry.data and entry.options.

    entry.data only holds what the initial config flow asked for (the domain
    selection); everything else lives in entry.options and falls back to
    DEFAULTS.
    """
    merged = dict(DEFAULTS)
    merged.update(entry.data)
    merged.update(entry.options)
    return merged
