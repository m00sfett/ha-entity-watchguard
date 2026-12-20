/**
 * Entity Watchguard dashboard card.
 *
 * Reads the per-domain problem sensors the Entity Watchguard integration
 * creates and renders them as collapsible rows. No build step on purpose —
 * plain custom elements, bundled with the integration, which serves this file
 * and registers it as a Lovelace resource.
 */

// Kept equal to manifest.json's "version" — tests/card/smoke.js enforces it.
const CARD_VERSION = "1.8.0";
// The custom element tag — note the dashes. The integration domain
// (entity_watchguard) is not a valid custom element name.
const CARD_TAG = "entity-watchguard-card";
const INTEGRATION = "entity_watchguard";

// Entities are identified through the entity registry (`platform`) rather than
// by the shape of their entity id. Ids only look like
// "binary_sensor.entity_watchguard_<domain>" until someone renames the device
// or the entity, after which id matching silently finds nothing.
// The id heuristic stays as a fallback for the case where hass.entities has no
// entry yet (a state arriving before the registry payload).
function belongsToIntegration(hass, entityId) {
  const entry = hass.entities?.[entityId];
  if (entry?.platform) return entry.platform === INTEGRATION;
  return entityId.includes(INTEGRATION);
}

const STRINGS = {
  de: {
      title: "Entity Watchguard",
      offline: "nicht verfügbar",
      allOk: "Alles verfügbar",
      warming: "Startphase läuft …",
      check: "Jetzt prüfen",
      recover: "Wiederherstellen",
      since: "seit",
      attempts: "Versuche",
      gaveUp: "aufgegeben",
      ignore: (label) => `Ignorieren (Label „${label}“)`,
      ignored: "Label gesetzt",
      checked: "Geprüft",
      recovering: "Wiederherstellung gestartet – Neuprüfung folgt",
      failed: "Fehlgeschlagen",
      noSensors: "Keine Entity-Watchguard-Sensoren gefunden.",
      more: (n) => `… und ${n} weitere`,
      groups: "Gruppen",
      threshold: "Schwelle",
      nextCheck: "nächste Prüfung",
      health: { starting: "startet", healthy: "gesund", degraded: "beeinträchtigt", failed: "gestört" },
      phase: {
        grace: "wartet auf Selbstheilung",
        verifying: "prüft nach Neuladen",
        retry_wait: "wartet auf nächsten Versuch",
        exhausted: "Versuche ausgeschöpft",
        rearming: "wartet auf stabile Erholung",
      },
      blocked: {
        report_only: "nur Melden",
        offline: "Verbindung getrennt",
        reconnecting: "Verbindung noch nicht stabil",
        hub_guard: "Hub-Schutz",
        reload_running: "Neuladen läuft",
        cooldown: "gerade erst neu geladen",
        queued: "in der Warteschlange",
        entry_unavailable: "Eintrag nicht ladebereit",
      },
      outcome: {
        recovered: "erholt", partial: "teilweise erholt", failed: "nicht erholt", self_healed: "selbst erholt",
      },
      reason: {
        unavailable: "nicht verfügbar", unknown: "unbekannt", missing: "fehlt",
        stale: "veraltet", out_of_range: "unplausibel", not_numeric: "keine Zahl",
      },
      disabled: (n) => `${n} deaktiviert`,
    },
  en: {
      title: "Entity Watchguard",
      offline: "unavailable",
      allOk: "All available",
      warming: "Warming up …",
      check: "Check now",
      recover: "Recover now",
      since: "since",
      attempts: "attempts",
      gaveUp: "gave up",
      ignore: (label) => `Ignore (label “${label}”)`,
      ignored: "Label applied",
      checked: "Checked",
      recovering: "Recovery started – re-check follows",
      failed: "Failed",
      noSensors: "No Entity Watchguard sensors found.",
      more: (n) => `… and ${n} more`,
      groups: "Groups",
      threshold: "threshold",
      nextCheck: "next check",
      health: { starting: "starting", healthy: "healthy", degraded: "degraded", failed: "failed" },
      phase: {
        grace: "waiting for self-healing",
        verifying: "verifying after reload",
        retry_wait: "waiting for the next attempt",
        exhausted: "attempts used up",
        rearming: "waiting for a stable recovery",
      },
      blocked: {
        report_only: "report only",
        offline: "connection down",
        reconnecting: "connection not stable yet",
        hub_guard: "hub guard",
        reload_running: "reload running",
        cooldown: "just reloaded",
        queued: "queued",
        entry_unavailable: "entry not ready",
      },
      outcome: {
        recovered: "recovered", partial: "partly recovered", failed: "not recovered", self_healed: "recovered on its own",
      },
      reason: {
        unavailable: "unavailable", unknown: "unknown", missing: "missing",
        stale: "stale", out_of_range: "implausible", not_numeric: "not a number",
      },
      disabled: (n) => `${n} disabled`,
  },
};

/** An explicit `language:` in the card config wins; otherwise the user's Home
 *  Assistant language, with the browser as the last fallback (and the only
 *  thing available before `hass` is set). */
function isGerman(hass, config) {
  const forced = (config?.language || "auto").toLowerCase();
  if (forced === "de" || forced === "en") return forced === "de";
  const lang = (
    hass?.locale?.language ||
    hass?.language ||
    navigator.language ||
    "en"
  ).toLowerCase();
  return lang.startsWith("de");
}

function strings(hass, config) {
  return isGerman(hass, config) ? STRINGS.de : STRINGS.en;
}

const HTML_ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

/** Entity names and ids come from the user's setup and land in innerHTML (and
 *  in title="…" attributes), so they have to be escaped. */
function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => HTML_ESCAPES[char]);
}

const DOMAIN_ICONS = {
  light: "mdi:lightbulb",
  switch: "mdi:toggle-switch",
  sensor: "mdi:gauge",
  binary_sensor: "mdi:radiobox-marked",
  climate: "mdi:thermostat",
  lock: "mdi:lock",
  camera: "mdi:cctv",
  alarm_control_panel: "mdi:shield-home",
  cover: "mdi:window-shutter",
  media_player: "mdi:cast",
  fan: "mdi:fan",
  vacuum: "mdi:robot-vacuum",
  device_tracker: "mdi:account",
  update: "mdi:package-up",
};

function relativeAge(iso) {
  const started = new Date(iso).getTime();
  if (Number.isNaN(started)) return "";
  const minutes = Math.max(0, Math.round((Date.now() - started) / 60000));
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} h ${minutes % 60} min`;
  return `${Math.floor(hours / 24)} d ${hours % 24} h`;
}

function timeOfDay(iso, german) {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleTimeString(german ? "de-DE" : "en-GB", {
    hour: "2-digit",
    minute: "2-digit",
  });
}

class EntityWatchguardCard extends HTMLElement {
  static getConfigElement() {
    return document.createElement(`${CARD_TAG}-editor`);
  }

  static getStubConfig() {
    return { type: `custom:${CARD_TAG}`, ignore_label: "offline" };
  }

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._expanded = new Set();
    this._flash = new Map();
    this._config = {};
  }

  get _t() {
    return strings(this._hass, this._config);
  }

  setConfig(config) {
    this._config = {
      show_ok_domains: true,
      show_groups: true,
      show_buttons: true,
      allow_ignore: true,
      ignore_label: "offline",
      ...config,
    };
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  getCardSize() {
    return 3 + this._expanded.size;
  }

  // --- data ----------------------------------------------------------
  _sensors() {
    if (!this._hass) return [];
    return Object.values(this._hass.states)
      .filter(
        (state) =>
          state.entity_id.startsWith("binary_sensor.") &&
          belongsToIntegration(this._hass, state.entity_id) &&
          state.attributes.status !== undefined &&
          // The per-domain sensors carry `domain`; the aggregate one does not.
          // Integration versions before 1.0.0 have no such attribute, so fall
          // back to the id shape those versions always produced.
          (state.attributes.domain !== undefined
            ? true
            : state.entity_id.startsWith("binary_sensor.entity_watchguard_") &&
              !state.entity_id.endsWith("_problem"))
      )
      .map((state) => ({
        entityId: state.entity_id,
        domain:
          state.attributes.domain ??
          state.entity_id.replace("binary_sensor.entity_watchguard_", ""),
        count: state.attributes.count || 0,
        status: state.attributes.status,
        details: state.attributes.details || [],
        truncated: state.attributes.truncated,
      }))
      .sort((a, b) => b.count - a.count || a.domain.localeCompare(b.domain));
  }

  // Health group sensors: plain sensors of this integration that
  // carry a `group_id` attribute. Absent groups leave the card as it was.
  _groups() {
    if (!this._hass) return [];
    return Object.values(this._hass.states)
      .filter(
        (state) =>
          state.entity_id.startsWith("sensor.") &&
          belongsToIntegration(this._hass, state.entity_id) &&
          state.attributes.group_id !== undefined
      )
      .map((state) => ({
        entityId: state.entity_id,
        key: `group:${state.attributes.group_id}`,
        name: state.attributes.friendly_name || state.attributes.group_id,
        health: state.state,
        ...state.attributes,
      }))
      .sort((a, b) => b.affected - a.affected || String(a.name).localeCompare(String(b.name)));
  }

  _groupMeta(group, T, german) {
    const parts = [
      `${group.affected}/${group.selected} · ${T.threshold} ${group.threshold}${
        group.threshold_type === "percent" ? " %" : ""
      }`,
    ];
    if (group.phase && group.phase !== "idle") {
      parts.push(T.phase[group.phase] || group.phase);
      if (group.attempts || group.phase !== "grace") {
        parts.push(`${group.attempts}/${group.max_attempts} ${T.attempts}`);
      }
      if (group.next_check) parts.push(`${T.nextCheck} ${timeOfDay(group.next_check, german)}`);
    }
    if (group.blocked) parts.push(T.blocked[group.blocked] || group.blocked);
    if (group.last_outcome) parts.push(T.outcome[group.last_outcome] || group.last_outcome);
    if (group.disabled_members?.length) parts.push(T.disabled(group.disabled_members.length));
    return parts.join(" · ");
  }

  _button(suffix) {
    if (!this._hass) return undefined;
    const ids = Object.keys(this._hass.states).filter(
      (id) => id.startsWith("button.") && belongsToIntegration(this._hass, id)
    );
    // The integration gives both buttons a translation key from 1.0.0 on, so
    // they are found whatever the entity or the device has been renamed to.
    const byKey = ids.find((id) => this._hass.entities?.[id]?.translation_key === suffix);
    if (byKey) return byKey;
    return ids.find((id) => id.includes(suffix));
  }

  // --- actions -------------------------------------------------------
  async _press(suffix, element) {
    const entityId = this._button(suffix);
    if (!entityId) {
      this._banner(`${this._t.failed}: button.…_${suffix}`);
      return;
    }
    const label = element.textContent;
    element.disabled = true;
    element.textContent = "…";
    try {
      await this._hass.callService("button", "press", { entity_id: entityId });
      this._banner(suffix === "check_now" ? this._t.checked : this._t.recovering);
    } catch (err) {
      this._banner(`${this._t.failed}: ${err.message || err}`);
    } finally {
      element.disabled = false;
      element.textContent = label;
    }
  }

  _banner(text) {
    this._bannerText = text;
    this._render();
    clearTimeout(this._bannerTimer);
    this._bannerTimer = setTimeout(() => {
      this._bannerText = null;
      this._render();
    }, 4000);
  }

  _moreInfo(entityId) {
    const event = new Event("hass-more-info", { bubbles: true, composed: true });
    event.detail = { entityId };
    this.dispatchEvent(event);
  }

  async _ignore(entityId) {
    const labelName = this._config.ignore_label || "offline";
    try {
      // Labels are addressed by id, and the id only exists once the label
      // does — create it on first use instead of making the user do it.
      const labels = await this._hass.callWS({ type: "config/label_registry/list" });
      let label = labels.find(
        (item) =>
          item.label_id === labelName ||
          item.name.toLowerCase() === labelName.toLowerCase()
      );
      if (!label) {
        label = await this._hass.callWS({
          type: "config/label_registry/create",
          name: labelName,
        });
      }
      const entry = await this._hass.callWS({
        type: "config/entity_registry/get",
        entity_id: entityId,
      });
      const next = new Set(entry.labels || []);
      next.add(label.label_id);
      await this._hass.callWS({
        type: "config/entity_registry/update",
        entity_id: entityId,
        labels: [...next],
      });
      this._note(entityId, this._t.ignored);
    } catch (err) {
      // Most likely a YAML entity (not in the registry) or missing admin
      // rights — say so on the row instead of failing silently.
      this._note(entityId, `${this._t.failed}: ${err.message || err}`);
    }
  }

  _note(entityId, text) {
    this._flash.set(entityId, text);
    this._render();
    setTimeout(() => {
      this._flash.delete(entityId);
      this._render();
    }, 4000);
  }

  _toggle(domain) {
    if (this._expanded.has(domain)) this._expanded.delete(domain);
    else this._expanded.add(domain);
    this._render();
  }

  // --- rendering -----------------------------------------------------
  _render() {
    if (!this._hass) return;
    const T = this._t;
    const german = isGerman(this._hass, this._config);
    const sensors = this._sensors();
    const total = sensors.reduce((sum, sensor) => sum + sensor.count, 0);
    const warming = sensors.some((sensor) => sensor.status === "warming_up");
    const visible = this._config.show_ok_domains
      ? sensors
      : sensors.filter((sensor) => sensor.count > 0);
    const groups = this._config.show_groups ? this._groups() : [];

    // `hass` is set again on *any* state change in the system, several times a
    // second on a busy install, and each render replaced the card's whole
    // innerHTML. That had two visible effects: a click whose mousedown target
    // gets removed before mouseup never becomes a click event, so expanding a
    // domain only worked sometimes — and the row under the pointer lost and
    // regained :hover, which read as a flickering grey frame. So rebuild only
    // when something actually on screen changed. The minute bucket is there to
    // keep the relative ages ("5 min") ticking.
    const signature = JSON.stringify([
      this._config,
      german,
      visible,
      groups,
      [...this._expanded].sort(),
      [...this._flash],
      this._bannerText,
      Math.floor(Date.now() / 60000),
    ]);
    if (signature === this._signature) return;
    this._signature = signature;

    if (!this.shadowRoot.querySelector("ha-card")) {
      this.shadowRoot.innerHTML = `<style>${EntityWatchguardCard.styles}</style><ha-card></ha-card>`;
    }
    const card = this.shadowRoot.querySelector("ha-card");

    let html = `
      <div class="header">
        <ha-icon icon="${total ? "mdi:shield-alert" : "mdi:shield-check"}"
                 class="${total ? "bad" : "good"}"></ha-icon>
        <div class="title">${esc(this._config.title ?? T.title)}</div>
        <div class="summary ${total ? "bad" : "good"}">
          ${warming ? T.warming : total ? `${total} ${T.offline}` : T.allOk}
        </div>
      </div>`;

    if (!sensors.length) {
      html += `<div class="empty">${T.noSensors}</div>`;
    }

    for (const sensor of visible) {
      const open = this._expanded.has(sensor.domain);
      const icon = DOMAIN_ICONS[sensor.domain] || "mdi:shape-outline";
      html += `
        <div class="row ${sensor.count ? "bad" : ""}" data-domain="${esc(sensor.domain)}">
          <ha-icon class="chevron" icon="${
            sensor.count ? (open ? "mdi:chevron-down" : "mdi:chevron-right") : "mdi:minus"
          }"></ha-icon>
          <ha-icon class="domain-icon" icon="${icon}"></ha-icon>
          <div class="domain">${esc(sensor.domain)}</div>
          <div class="badge ${sensor.count ? "bad" : "good"}">${sensor.count}</div>
        </div>`;

      if (!open || !sensor.count) continue;

      html += `<div class="details">`;
      for (const item of sensor.details) {
        const note = this._flash.get(item.entity_id);
        html += `
          <div class="detail">
            <div class="detail-main" data-entity="${esc(item.entity_id)}">
              <div class="name">
                <span class="name-text" title="${esc(item.name)}">${esc(item.name)}</span>
                ${item.given_up ? `<span class="tag">${T.gaveUp}</span>` : ""}
              </div>
              <div class="meta" title="${esc(item.entity_id)}">${esc(item.entity_id)}</div>
              <div class="meta">
                ${T.since} ${timeOfDay(item.since, german)} (${relativeAge(item.since)})
                ${item.attempts ? ` · ${item.attempts} ${T.attempts}` : ""}
              </div>
            </div>
            ${
              this._config.allow_ignore
                ? `<button class="ignore" data-ignore="${esc(item.entity_id)}"
                     title="${T.ignore(esc(this._config.ignore_label || "offline"))}">
                     <ha-icon icon="mdi:label-off-outline"></ha-icon>
                   </button>`
                : ""
            }
          </div>
          ${note ? `<div class="note">${esc(note)}</div>` : ""}`;
      }
      if (sensor.truncated) {
        html += `<div class="note">${T.more(sensor.count - sensor.details.length)}</div>`;
      }
      html += `</div>`;
    }

    if (groups.length) html += `<div class="section">${T.groups}</div>`;
    for (const group of groups) {
      const open = this._expanded.has(group.key);
      const bad = group.health === "failed" ? "bad" : group.health === "degraded" ? "warn" : "";
      html += `
        <div class="row ${bad}" data-domain="${esc(group.key)}">
          <ha-icon class="chevron" icon="${
            group.affected ? (open ? "mdi:chevron-down" : "mdi:chevron-right") : "mdi:minus"
          }"></ha-icon>
          <ha-icon class="domain-icon" icon="mdi:heart-pulse"></ha-icon>
          <div class="domain">
            <div class="name-text" title="${esc(group.name)}">${esc(group.name)}</div>
            <div class="meta">${esc(this._groupMeta(group, T, german))}</div>
          </div>
          <div class="badge ${bad || "good"}">${esc(T.health[group.health] || group.health)}</div>
        </div>`;
      if (!open || !group.affected) continue;
      html += `<div class="details">`;
      for (const item of group.failing || []) {
        html += `
          <div class="detail">
            <div class="detail-main" data-entity="${esc(item.entity_id)}">
              <div class="meta" title="${esc(item.entity_id)}">
                ${esc(item.entity_id)} – ${esc(T.reason[item.reason] || item.reason)}
              </div>
            </div>
          </div>`;
      }
      if (group.last_error) html += `<div class="note">${esc(group.last_error)}</div>`;
      html += `</div>`;
    }

    if (this._bannerText) {
      html += `<div class="banner">${esc(this._bannerText)}</div>`;
    }

    if (this._config.show_buttons) {
      // Plain <button>s on purpose: mwc-button / ha-icon-button are frontend
      // internals and aren't reliably registered for custom cards.
      html += `
        <div class="actions">
          <button class="action" data-press="check_now">${T.check}</button>
          <button class="action" data-press="recover_now">${T.recover}</button>
        </div>`;
    }

    card.innerHTML = html;

    card.querySelectorAll("[data-domain]").forEach((element) =>
      element.addEventListener("click", () => this._toggle(element.dataset.domain))
    );
    card.querySelectorAll("[data-entity]").forEach((element) =>
      element.addEventListener("click", () => this._moreInfo(element.dataset.entity))
    );
    card.querySelectorAll("[data-ignore]").forEach((element) =>
      element.addEventListener("click", (event) => {
        event.stopPropagation();
        this._ignore(element.dataset.ignore);
      })
    );
    card.querySelectorAll("[data-press]").forEach((element) =>
      element.addEventListener("click", () => this._press(element.dataset.press, element))
    );
  }
}

EntityWatchguardCard.styles = `
  ha-card { padding: 12px 8px 4px; }
  .header { display: flex; align-items: center; gap: 10px; padding: 0 8px 8px; }
  /* min-width: 0 everywhere a flex child holds text — without it a flex item
     refuses to shrink below its content and long names push out of the card. */
  .title {
    font-size: 1.1rem; font-weight: 500; flex: 1; min-width: 0;
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  }
  .summary { font-size: .9rem; flex: 0 0 auto; }
  .good { color: var(--success-color, #43a047); }
  .bad { color: var(--error-color, #db4437); }
  .empty { padding: 8px 12px; color: var(--secondary-text-color); }
  .row {
    display: flex; align-items: center; gap: 8px;
    padding: 6px 8px; border-radius: 8px; cursor: pointer;
  }
  .row:hover { background: var(--secondary-background-color); }
  .row .chevron { --mdc-icon-size: 20px; color: var(--secondary-text-color); }
  .row .domain-icon { --mdc-icon-size: 20px; color: var(--state-icon-color, #44739e); }
  .domain {
    flex: 1; min-width: 0;
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  }
  .badge {
    min-width: 24px; text-align: center; border-radius: 12px;
    padding: 1px 8px; font-size: .85rem;
    background: var(--secondary-background-color);
  }
  .badge.bad { background: var(--error-color, #db4437); color: #fff; }
  .badge.warn { background: var(--warning-color, #ffa600); color: #fff; }
  .section {
    font-size: .8rem; color: var(--secondary-text-color);
    padding: 10px 8px 2px; border-top: 1px solid var(--divider-color); margin-top: 6px;
  }
  .details { padding: 0 8px 4px 36px; }
  .detail { display: flex; align-items: center; gap: 4px; }
  .detail-main { flex: 1; min-width: 0; padding: 4px 0; cursor: pointer; }
  .detail-main:hover .name-text { text-decoration: underline; }
  .name { display: flex; align-items: center; gap: 6px; min-width: 0; font-size: .95rem; }
  .name-text { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .meta {
    font-size: .75rem; color: var(--secondary-text-color);
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  }
  .tag {
    flex: 0 0 auto;
    font-size: .7rem; padding: 1px 6px; border-radius: 8px;
    background: var(--error-color, #db4437); color: #fff;
  }
  .note { font-size: .75rem; color: var(--secondary-text-color); padding: 2px 0 6px; }
  .banner {
    margin: 4px 8px 0; padding: 6px 10px; border-radius: 8px;
    font-size: .85rem;
    background: var(--secondary-background-color);
    color: var(--primary-text-color);
  }
  .ignore {
    flex: 0 0 auto; display: inline-flex; align-items: center; justify-content: center;
    width: 32px; height: 32px; padding: 0;
    border: none; border-radius: 50%; cursor: pointer;
    background: none; color: var(--secondary-text-color);
    --mdc-icon-size: 20px;
  }
  .ignore:hover { background: var(--secondary-background-color); color: var(--primary-text-color); }
  .actions {
    display: flex; justify-content: flex-end; gap: 8px;
    border-top: 1px solid var(--divider-color); margin-top: 8px; padding: 8px 4px;
  }
  .action {
    font: inherit; font-size: .9rem; font-weight: 500;
    padding: 6px 14px; border-radius: 18px; cursor: pointer;
    border: 1px solid var(--divider-color);
    background: none; color: var(--primary-color, #03a9f4);
  }
  .action:hover:not([disabled]) { background: var(--secondary-background-color); }
  .action[disabled] { opacity: .5; cursor: default; }
`;

class EntityWatchguardCardEditor extends HTMLElement {
  setConfig(config) {
    this._config = config;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
  }

  _emit(changes) {
    this._config = { ...this._config, ...changes };
    const event = new CustomEvent("config-changed", {
      detail: { config: this._config },
      bubbles: true,
      composed: true,
    });
    this.dispatchEvent(event);
  }

  _render() {
    if (!this._config) return;
    const conf = this._config;
    const T = strings(this._hass, this._config);
    const DE = isGerman(this._hass, this._config);
    // Native inputs, same reasoning as the card itself: no dependency on
    // frontend-internal elements that may not be registered.
    const check = (key, label) => `
      <label class="ewg-row">
        <input type="checkbox" id="${key}" ${conf[key] !== false ? "checked" : ""}>
        <span>${label}</span>
      </label>`;

    this.innerHTML = `
      <style>
        .ewg-form { display: flex; flex-direction: column; gap: 12px; padding: 8px 0; }
        .ewg-field { display: flex; flex-direction: column; gap: 4px; }
        .ewg-field span { font-size: .8rem; color: var(--secondary-text-color); }
        .ewg-field input, .ewg-field select {
          font: inherit; padding: 8px; border-radius: 4px;
          border: 1px solid var(--divider-color);
          background: var(--card-background-color); color: var(--primary-text-color);
        }
        .ewg-row { display: flex; align-items: center; gap: 8px; cursor: pointer; }
      </style>
      <div class="ewg-form">
        <label class="ewg-field">
          <span>${DE ? "Titel" : "Title"}</span>
          <input type="text" id="title" value="${esc(conf.title ?? T.title)}">
        </label>
        <label class="ewg-field">
          <span>${DE ? "Label zum Ignorieren" : "Label used for ignoring"}</span>
          <input type="text" id="ignore_label" value="${esc(conf.ignore_label ?? "offline")}">
        </label>
        <label class="ewg-field">
          <span>${DE ? "Sprache" : "Language"}</span>
          <select id="language">
            <option value="auto" ${(conf.language ?? "auto") === "auto" ? "selected" : ""}>
              ${DE ? "Automatisch (Home Assistant)" : "Automatic (Home Assistant)"}
            </option>
            <option value="de" ${conf.language === "de" ? "selected" : ""}>Deutsch</option>
            <option value="en" ${conf.language === "en" ? "selected" : ""}>English</option>
          </select>
        </label>
        ${check("show_ok_domains", DE ? "Saubere Domains anzeigen" : "Show clean domains")}
        ${check("show_groups", DE ? "Gesundheitsgruppen anzeigen" : "Show health groups")}
        ${check("show_buttons", DE ? "Buttons anzeigen" : "Show buttons")}
        ${check("allow_ignore", DE ? "Ignorieren erlauben" : "Allow ignoring")}
      </div>`;

    this.querySelectorAll('input[type="text"]').forEach((field) =>
      field.addEventListener("input", () => this._emit({ [field.id]: field.value }))
    );
    this.querySelectorAll('input[type="checkbox"]').forEach((toggle) =>
      toggle.addEventListener("change", () => this._emit({ [toggle.id]: toggle.checked }))
    );
    this.querySelectorAll("select").forEach((select) =>
      select.addEventListener("change", () => {
        this._emit({ [select.id]: select.value });
        this._render(); // the editor's own labels follow the choice
      })
    );
  }
}

console.info(
  `%c ENTITY-WATCHGUARD-CARD %c ${CARD_VERSION} `,
  "color: white; background: #d32f2f; font-weight: 700;",
  "color: #d32f2f; background: white; font-weight: 700;"
);

// Guarded so a second copy (e.g. the retired standalone HACS card still
// listed as a resource) doesn't throw "has already been defined".
if (!customElements.get(CARD_TAG)) {
  customElements.define(CARD_TAG, EntityWatchguardCard);
  customElements.define(`${CARD_TAG}-editor`, EntityWatchguardCardEditor);
}

window.customCards = window.customCards || [];
if (!window.customCards.some((card) => card.type === CARD_TAG)) window.customCards.push({
  type: CARD_TAG,
  name: "Entity Watchguard",
  description: isGerman(null, null)
    ? "Nicht verfügbare Entities pro Domain, mit Wiederherstellungs-Buttons"
    : "Unavailable entities per domain, with recovery buttons",
  preview: true,
});
