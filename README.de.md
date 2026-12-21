# Entity Watchguard

> **Fork-Hinweis:** Dieses Repository ist ein Fork von [LuckyTriple7/ha-entity-watchguard](https://github.com/LuckyTriple7/ha-entity-watchguard).
> Integrations-Domain (`entity_watchguard`), Dateien, Entity-Unique-IDs, Dienste, Events und Dashboard-Karte bleiben unverändert, damit Feature-Commits sauber per Merge oder Cherry-Pick ins Original übernommen werden können.
> Dieser Fork erscheint **nicht** im Standardkatalog von HACS oder Marketplace. Die Installation erfolgt als [Custom Repository](#installation-custom-repository-oder-manuell) oder manuell; Probleme mit diesem Fork bitte unter [m00sfett/ha-entity-watchguard/issues](https://github.com/m00sfett/ha-entity-watchguard/issues) melden (nicht im Original-Repository).
>
> Dank an den Original-Autor (`@LuckyTriple7`):
>
> [![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-ffdd00?style=for-the-badge&logo=buy-me-a-coffee&logoColor=black)](https://buymeacoffee.com/luckytriple7)

[English](README.md) · **Deutsch**

Home-Assistant-Integration, die Entities auf den Zustand `unavailable` überwacht, sie pro Domain oder pro Gerät meldet und versucht, sie zurückzuholen — der über die Oberfläche konfigurierbare Ersatz für einen Stapel handgeschriebener `unavailable`-Template-Sensoren.

## Funktionen

- Ein `problem`-Binärsensor pro überwachter Domain (`light`, `switch`, `sensor`, `binary_sensor`, …), der die betroffenen Entities in seinen Attributen auflistet, dazu ein Gesamt-Problemsensor
- Zähler für **nicht verfügbare Entities** und **nicht verfügbare Geräte** — ein ausgefallenes Gerät mit einem Dutzend Entities zählt beim Gerätesensor einmal, die Gerätenamen stehen in den Attributen, ebenso welche davon komplett ausgefallen sind
- Optionaler **Zählsensor pro Domain** (standardmäßig deaktiviert), der die Anzahl nicht verfügbarer Entities direkt als Zustand zeigt
- Überwachte Domains in der Oberfläche als Checkbox-Liste auswählen — die Liste bietet jede Domain an, die es in deiner Instanz gibt, und *Alle vorhandenen Domains auswählen* hakt alle auf einmal an
- Ausnahmen per **Label**, **Entity**, **Gerät**, **Bereich**, **Integration**, **Entity-Kategorie** (z. B. Diagnose) und **Regex-Muster** auf die Entity-ID
- Eskalierende Wiederherstellung: Stufe 1 fragt die Entity erneut ab (`homeassistant.update_entity`), Stufe 2 lädt den Config-Entry der zugehörigen Integration neu. Stufe 2 wiederholt sich in großem Abstand und gibt nach einer einstellbaren Zahl von Versuchen auf
- Stufe 1 wird bei Push-Integrationen (MQTT, ZHA, ESPHome …) automatisch übersprungen — erneutes Abfragen kann dort nichts bewirken
- **Events** für jede Wiederherstellungsaktion, ihr Ergebnis und jede danach zurückgekehrte Entity – für Recovery-Statistiken mit Automationen und Recorder ([Events](#events))
- Startkarenz: Nach einem Neustart von Home Assistant bleibt die Integration eine einstellbare Zeit still, weil Entities einige Minuten brauchen, bis sie da sind
- Drei Meldewege, jeder einzeln abschaltbar: **persistente Benachrichtigungen** (aktualisieren sich selbst, verschwinden automatisch), **Reparatur-Hinweise** (pro Domain ignorierbar) und ein optionaler **Notify-Dienst** für Push aufs Handy
- Melden **pro Domain** oder **pro Gerät**: Pro Gerät ist ein totes Gerät eine Zeile über alle seine Domains, gemeldet werden nur komplett ausgefallene Geräte, und ein Stromausfall schickt einen Push statt einem pro Gerät ([Benachrichtigungen](#benachrichtigungen))
- Buttons **Jetzt prüfen** / **Wiederherstellen** für alles, worauf du nicht warten willst
- Eingebaute **Dashboard-Karte** mit Zeilen pro Domain, Ausfall-Details pro Entity und einer Ein-Klick-Aktion „diese Entity ignorieren" — wird automatisch registriert, nichts separat zu installieren
- Schonend für die CPU: ein Scan im Arbeitsspeicher pro Intervall (Standard 60 s), kein Template-Rendering und keine State-Change-Listener. Lange Entity-Listen bleiben aus dem Recorder heraus

## Funktionsweise

In jedem Prüfintervall geht die Integration die Zustände der überwachten Domains durch und behält die, die `unavailable` und nicht ausgenommen sind. Jede solche Entity bekommt einen „Ausfall"-Eintrag mit dem Startzeitpunkt. Ab da:

```
unavailable erkannt
   ├─ Karenzzeit ........... kurzes Flattern wird ignoriert
   ├─ Stufe 1 .............. homeassistant.update_entity (bei Push-Integrationen übersprungen)
   ├─ Stufe 2 .............. Config-Entry neu laden — nur wenn genug davon
   │                         betroffen ist, wiederholt im Wiederholungsintervall
   ├─ Melde-Verzögerung .... Benachrichtigung / Reparatur-Hinweis / Notify-Dienst
   └─ aufgeben ............. keine Versuche mehr, Meldung bleibt
```

Der Eintrag verschwindet in dem Moment, in dem die Entity wieder verfügbar ist — jeder Timer startet beim nächsten Ausfall also von vorn.

## Dashboard-Karte

Die Integration bringt ihre eigene Dashboard-Karte mit, `custom:entity-watchguard-card` — eine Zeile pro überwachter Domain, aufklappbar zu den tatsächlich fehlenden Entities, mit den Wiederherstellungs-Aktionen direkt daneben. Separat installieren musst du nichts.

| Alles in Ordnung | Ein Ausfall, aufgeklappt |
|---|---|
| ![Entity Watchguard Card mit allen Domains verfügbar](images/card-all-ok.png) | ![Entity Watchguard Card mit 18 nicht verfügbaren Sensor-Entities](images/card-outage.png) |

Karte hinzufügen, nach **Entity Watchguard** suchen, oder per YAML:

```yaml
type: custom:entity-watchguard-card
title: Entity Watchguard      # optional
show_ok_domains: true         # auch Domains ohne Problem auflisten
show_buttons: true            # Jetzt prüfen / Wiederherstellen
allow_ignore: true            # Ignorieren-Aktion pro Entity
ignore_label: offline         # Label, das diese Aktion setzt
language: auto                # auto | de | en
```

- Eine Zeile pro überwachter Domain mit Zähler; Klick klappt die betroffenen Entities auf
- Jede Entity zeigt, seit wann sie weg ist, wie viele Wiederherstellungsversuche liefen und ob Watchguard aufgegeben hat
- Der Label-Button setzt dein Ignorier-Label auf diese Entity — ab dem nächsten Scan ist sie ausgenommen, sofern dieses Label unter Konfigurieren → Ausnahmen eingetragen ist. Das Label wird bei der ersten Verwendung angelegt
- Deutsch und Englisch, folgt der Home-Assistant-Sprache des Benutzers; mit grafischem Editor
- Findet ihre Entities über die Entity-Registry (Plattform, Attribut `domain`, Translation-Keys) — umbenannte Entities oder ein umbenanntes Gerät brechen sie nicht

### Wie die Karte geladen wird

Die Integration stellt die Karte unter `/entity_watchguard_static/entity-watchguard-card.js` bereit und pflegt **eine** Lovelace-Ressource (Einstellungen → Dashboards → ⋮ → Ressourcen), die darauf zeigt:

- beim Start angelegt, falls sie fehlt; nach einem Update wird ihr `?v=` angepasst, damit der Browser die neue Karte lädt
- nur dieser eine Eintrag wird je angefasst — deine übrigen Ressourcen bleiben unberührt
- **beim Löschen der Integration wird sie wieder entfernt**
- werden die Ressourcen per YAML verwaltet, wird nichts geschrieben; das Log nennt die URL, die du selbst als `module`-Ressource einträgst

Nach einem Update den Browser einmal neu laden (Strg+F5 / Cmd+Shift+R).

### Umstieg von der eigenständigen Karte (1.0.x)

In 1.0.x war die Karte ein eigenes Dashboard-Repository, *Entity Watchguard Card*. Das ist eingestellt — entferne es unter **Einstellungen → Marketplace**. Bis dahin werden beide Kopien geladen; das ist harmlos, nur die erste definiert die Karte, und das Log erinnert dich daran. An deiner Kartenkonfiguration ändert sich nichts.

## Installation (Custom Repository oder manuell)

Voraussetzung: Home Assistant 2024.12.0 oder neuer (ab Home Assistant 2026.11 ist HACS als **Einstellungen → Marketplace** integriert; bis 2026.10 direkt über **HACS**).

> **Kein Parallelbetrieb mit dem Original:** Beide Repositories nutzen dieselbe Integrations-Domain (`entity_watchguard`). In `custom_components/entity_watchguard` kann nur eine der beiden Versionen liegen.

### Option A: Custom Repository (empfohlen)

1. **HACS** (oder ab HA 2026.11 **Einstellungen → Marketplace**) öffnen → Menü (**⋮**) → **Benutzerdefinierte Repositories** (*Custom repositories*)
2. `https://github.com/m00sfett/ha-entity-watchguard` mit Kategorie **Integration** hinzufügen
3. **Entity Watchguard** in der Liste öffnen und **Herunterladen** / **Installieren** wählen (getaggtes Release verwenden)
4. Home Assistant neu starten

### Option B: Manuell kopieren

1. Ein Release-Archiv unter [Releases](https://github.com/m00sfett/ha-entity-watchguard/releases) herunterladen
2. `custom_components/entity_watchguard` in das Verzeichnis `config/custom_components/` von Home Assistant kopieren
3. Home Assistant neu starten

### Testen, Wechsel und Rollback

- **Zuerst isoliert testen:** Neue Versionen und Gesundheitsgruppen zuerst in einer separaten Home-Assistant-Instanz ohne produktive Geräte und Automationen prüfen.
- **Wechsel vom Original zum Fork:** Vorher ein Home-Assistant-Backup anlegen. Das Original-Repository in HACS/Marketplace entfernen (die Integration unter **Einstellungen → Geräte & Dienste** dabei **nicht** löschen, wenn die vorhandene Konfiguration erhalten bleiben soll), diesen Fork als Custom Repository eintragen, installieren und Home Assistant neu starten.
- **Rollback zum Original:** Diesen Fork in HACS/Marketplace entfernen (oder `custom_components/entity_watchguard` löschen), `LuckyTriple7/ha-entity-watchguard` wieder installieren und Home Assistant neu starten. Wenn Fork-spezifische Optionen wie Gesundheitsgruppen angelegt wurden, diese vorher entfernen oder das Backup von vor dem Wechsel einspielen, damit keine ungenutzten Optionsfelder zurückbleiben.

## Konfiguration

**Einstellungen → Geräte & Dienste → Integration hinzufügen → Entity Watchguard**, dann die zu überwachenden Domains anhaken. *Alle vorhandenen Domains auswählen* hakt jede Domain an, für die es in deiner Instanz Entities gibt, und öffnet das Formular erneut, damit du einzelne vor dem Speichern wieder abwählen kannst; Helfer, Automationen, Skripte, Szenen, Zonen, `update`, `event` und ähnliche Domains bleiben außen vor (von Hand lassen sie sich weiter anhaken). Alles Weitere nutzt Standardwerte und lässt sich später unter **Konfigurieren** ändern:

| Schritt | Einstellung | Standard | Hinweise |
|---|---|---|---|
| Zeiten | Startverzögerung | 300 s | Zählt ab dem Moment, in dem HA fertig gestartet ist |
| Zeiten | Prüfintervall | 60 s | Wie oft die Zustände gescannt werden |
| Zeiten | Karenzzeit | 120 s | So lange muss eine Entity durchgehend nicht verfügbar sein, bevor sie gemeldet wird |
| Wiederherstellung | Stufe 1 (Entity aktualisieren) | an, nach 300 s | `homeassistant.update_entity` — sanft. Bei Push-Integrationen (`iot_class: *_push`) automatisch übersprungen, dort wäre es wirkungslos |
| Wiederherstellung | Stufe 2 (Config-Entry neu laden) | aus, nach 900 s | Wirksamer, aber alle Entities dieser Integration sind kurz weg |
| Wiederherstellung | Nur neu laden ab | 50 % | Anteil der Entities des Config-Entry, der nicht verfügbar sein muss. Hub-Integrationen (MQTT, ZHA, Z-Wave) haben **einen** Config-Entry für hunderte Entities — ohne diese Schwelle würde ein einzelner toter Sensor den ganzen Broker neu starten. `0` schaltet die Prüfung ab |
| Wiederherstellung | Reload-Cooldown | 3600 s | Mindestabstand zwischen zwei Reloads desselben Config-Entry |
| Wiederherstellung | Maximale Reloads pro Prüflauf | 3 | Schutz vor einem Reload-Sturm |
| Wiederherstellung | Stufe 2 wiederholen alle | 3600 s | `0` = Stufe 2 nur einmal pro Ausfall versuchen |
| Wiederherstellung | Aufgeben nach | 3 Versuchen | `0` = nie aufgeben. Ein Gerät, das schlicht ausgeschaltet ist, lohnt kein ewiges Neuladen; es bleibt gemeldet, nur ohne weitere Versuche |
| Ausnahmen | Labels | – | An Entity, Gerät oder Bereich gesetzt; z. B. ein `offline`-Label für bewusst abgeschaltete Geräte |
| Ausnahmen | Entities / Geräte / Bereiche | – | Explizite Auswahl |
| Ausnahmen | Integrationen | – | Alles, was diese Integration liefert, z. B. `shelly`, `mqtt`, `hue` — praktisch für ein ganzes System, das bewusst offline ist |
| Ausnahmen | Entity-Kategorien | – | **Konfiguration** und/oder **Diagnose**. Diagnose-Entities (Signalstärke, Firmware-Update, „zuletzt gesehen“, Uptime) fallen oft aus, während das Gerät selbst läuft. Vorsicht: Manche Integrationen legen dort auch einen Verbindungsstatus ab, z. B. der *Status*-Sensor von ESPHome — wer Diagnose ausschließt, blendet den mit aus. Ausgeschlossene Entities zählen auch nicht mit, wenn entschieden wird, ob ein Gerät *komplett* ausgefallen ist |
| Ausnahmen | Muster | – | Regex auf die Entity-ID, z. B. `.*_internet_access$` |
| Benachrichtigungen | Persistente Benachrichtigungen | an | Aktualisiert sich selbst, verschwindet automatisch. Pro Domain: eine Benachrichtigung pro Domain, Entities desselben Geräts zu einer Zeile zusammengefasst. Pro Gerät: eine Benachrichtigung für alle Domains (siehe *Melden pro*) |
| Benachrichtigungen | Reparatur-Hinweise | an | Spiegelt dieselben Ausfälle nach Einstellungen → Reparaturen, wo sie pro Domain ignoriert werden können |
| Benachrichtigungen | Benachrichtigen nach | 900 s | Gedacht für *nach* den fehlgeschlagenen Wiederherstellungsversuchen |
| Benachrichtigungen | Melden pro | Domain | Was persistente Benachrichtigung und Notify-Dienst melden. **Domain**: jede nicht verfügbare Entity, eine Benachrichtigung pro Domain. **Gerät**: nur Geräte, deren überwachte Entities *alle* nicht verfügbar sind — ein toter Shelly mit Entities in drei Domains ist eine Zeile statt drei Benachrichtigungen; ein Gerät, bei dem nur das Firmware-Update-Entity hängt, wird nicht gemeldet. Entities ohne Gerät (Templates, Helfer) stehen in einem eigenen Abschnitt. **Beides**: Domain- und Gerätebenachrichtigungen nebeneinander. Reparatur-Hinweise bleiben immer pro Domain |
| Benachrichtigungen | Notify-Dienst | – | Optional, z. B. `notify.mobile_app_handy`. Wird nur gerufen, wenn etwas ausfällt oder zurückkommt, nie bei jedem Prüflauf. Pro Gerät landet alles, was sich in einem Prüflauf geändert hat, in einer Nachricht — ein Stromausfall mit fünf toten Geräten schickt einen Push |

Es wird nur eine Instanz unterstützt — sie überwacht die gesamte Home-Assistant-Instanz.

## Gesundheitsgruppen

Der Domain-Scan beantwortet *was ist nicht verfügbar*. Eine Gesundheitsgruppe beantwortet *tut diese Integration ihren Job*: Man wählt einige Entities eines Integrationseintrags, auf die es ankommt, und eine Schwelle. Ein Hub kann seine Thermostate behalten, während alle Komforttemperatur-Sensoren weg sind — 9 von 152 Entities, weit unter den 50 %, die Stufe 2 braucht, und doch ist genau der wichtige Teil ausgefallen.

**Konfigurieren → Gesundheitsgruppen → Gruppe hinzufügen**:

| Einstellung | Hinweise |
|---|---|
| Gruppen-ID | Stabil, klein geschrieben (`comfort`), später nicht änderbar; zugleich die Unique ID des Sensors |
| Integrationseintrag | Der Eintrag, zu dem die Mitglieder gehören — und der neu geladen wird |
| Mitglieder | Ausdrücklich gewählte Entities dieses Eintrags. Gespeichert per Registry-ID, eine Umbenennung behält die Gruppe. Deaktivierte Entities zählen in keine Richtung |
| Schwelle | Anzahl Mitglieder (`3` = 3 von 9) oder Prozent, jeweils einschließlich. Unerreichbare Schwellen werden abgelehnt |
| Modus | **Nur melden** (Standard) oder **Melden und wiederherstellen** |
| Hub-Schutz | Auch Gruppen-Neuladen braucht den Stufe-2-Anteil am ganzen Eintrag, außer *Hub-Schutz übergehen* ist gesetzt |
| Ausfallarten | `unavailable` zählt immer. `unknown`, fehlende Entities, veraltete Werte (seit X Sekunden keine Meldung — ein Wert, der unverändert immer wieder bestätigt wird, ist *nicht* veraltet) und Werte außerhalb optionaler Grenzen zählen nur, wenn eingeschaltet. `0` ist eine gültige Grenze und ein gültiger Wert |

Jede Gruppe bekommt einen Sensor (`healthy` / `degraded` / `failed` / `starting`) mit `selected`, `affected`, `threshold`, `reason`, den ausgefallenen Mitgliedern samt Grund, `phase`, `attempts`, `next_check`, `last_outcome` und `blocked` (warum ein fälliges Neuladen wartet: `report_only`, `hub_guard`, `offline`, `reconnecting`, `cooldown`, `reload_running`, `queued`, `entry_unavailable`). Die Karte listet Gruppen unter den Domains.

**Wiederherstellung** (Gruppen im Modus Wiederherstellen, *Konfigurieren → Gesundheitsgruppen → Gruppen-Wiederherstellung und Verbindung*): ein Vorfall pro Integrationseintrag, gemeinsam für alle seine Gruppen und die bisherige Stufe 2, die den Eintrag in Ruhe lässt, solange der Vorfall läuft.

| Einstellung | Standard | Hinweise |
|---|---|---|
| Warten vor dem ersten Neuladen | 600 s | Zwischendurch erholt = kein Neuladen |
| Prüfen nach dem Neuladen | 120 s | Bewertet die auslösenden Gruppen neu: *erholt*, *teilweise* (unter der Schwelle, nicht alle zurück) oder *nicht erholt* |
| Warten vor dem nächsten Neuladen | 600 s | |
| Neuladeversuche | 2 | Gezählt und gespeichert **vor** jedem Neuladen: Neustarts und fehlgeschlagene Neuladevorgänge geben keine Versuche zurück. Danach ein Alarm (dauerhafte Benachrichtigung und Notify-Dienst), nie bei Erfolg, nach einem Neustart nicht wiederholt |
| Stabilzeit bis zur Wiederfreigabe | 600 s | Nach Erholung oder Alarm müssen die Gruppen so lange unter der Schwelle bleiben, bevor ein neuer Vorfall beginnen kann. Erneutes Ausfallen in dieser Zeit setzt den alten Vorfall fort |
| Zusätzliche Prüfzeiten | – | `HH:MM` Ortszeit, z. B. `05:30` kurz vor einem Heizplan |
| Verbindungssensor | – | Ein Binärsensor (z. B. die WAN-Verbindung des Routers). Solange er aus ist oder kürzer als die Stabilzeit (300 s) an, warten automatische Neuladevorgänge (Gruppen und Stufe 2), **ohne Versuche zu verbrauchen**. Bereich *Cloud* (Standard) hält nur Integrationen zurück, die nicht `local_*` sind; *Alle* hält jede Integration zurück. *Maximale Neuladevorgänge pro Prüfung* begrenzt die Warteschlange nach dem Wiederverbinden |

### Sichere Migration und Nur-melden-Beispiel

Für dieselbe Integration dürfen nie zwei Reparatur-Schleifen parallel laufen (etwa eine bestehende Reload-Automation und die Watchguard-Gruppenwiederherstellung). Gesundheitsgruppen deshalb schrittweise einführen:

1. **Isoliert testen:** Gruppenregeln und Neustartverhalten zuerst auf einer getrennten Testinstanz prüfen.
2. **Im Modus „Nur melden“ starten:** Die Gruppe im Modus **Nur melden** anlegen und bestehende Automationen unverändert lassen. Prüfen, ob der Gruppensensor echte Ausfälle ohne Fehlalarme erkennt.
3. **Sensorstatus und Attribute prüfen:** Den Gruppensensor (z. B. `sensor.entity_watchguard_room_climate`: `healthy` / `degraded` / `failed`), `affected`, `selected`, `reason`, `failing` und `blocked` (`report_only` bei Ausfall im Melde-Modus) im Normalbetrieb und bei echten Ausfällen beobachten.
4. **Sauber umschalten:** Erst wenn die Erkennung zuverlässig passt, eine eventuell vorhandene Reload-Automation für denselben Integrationseintrag abschalten, Hub-Schutz und optionalen Verbindungssensor prüfen und die Gruppe auf **Melden und wiederherstellen** stellen.
5. **Rollback offenhalten:** Zurückstellen auf **Nur melden** stoppt automatische Gruppen-Reloads sofort, ohne den Gruppensensor zu entfernen.

**Beispiel (Beobachtung eines Hubs mit mehreren Sensoren im Modus „Nur melden“):**

| Einstellung | Beispielwert | Zweck |
|---|---|---|
| Gruppen-ID | `room_climate` | Stabile ID für den Gruppensensor (standardmäßig `sensor.entity_watchguard_room_climate`) |
| Integrationseintrag | *(Ziel-Hub-Eintrag wählen)* | Eintrag, dessen Sensoren beobachtet werden |
| Mitglieder | 4 Temperatursensoren dieses Hubs | Nur relevante Messwerte, keine Nebensensoren |
| Schwelle | `2` (Anzahl) | Gruppe wird `failed`, sobald mindestens 2 Sensoren ausfallen |
| Modus | `Nur melden` | Reine Beobachtung ohne automatisches Neuladen |
| Ausfallarten | `unavailable` (immer an), `unknown`, veraltete Werte (`1800` s), Grenzen `-30` bis `60` | Erkennt fehlende, veraltete und unplausible Werte, ohne in den Hub einzugreifen |

## Benachrichtigungen

*Melden pro* (Konfigurieren → Benachrichtigungen) legt fest, was die persistente Benachrichtigung und der Notify-Dienst melden. Beispiel: ein toter Shelly mit Entities in `light` und `switch`, eine Flurlampe, die am Schalter aus ist, eine Steckdose, deren Relais weg ist, während ihre LED noch läuft, und ein Template-Licht ohne Gerät.

**Pro Domain** (Standard): eine Benachrichtigung pro Domain, jede nicht verfügbare Entity, Entities desselben Geräts zu einer Zeile zusammengefasst.

```
Entity Watchguard – light (4)
Nicht verfügbare Entities in `light`:
• Flurlampe (light.flur) – seit 20.11.2026 08:10
• Shelly Küche: 2 Entities (light.relay1, light.relay2) – seit 20.11.2026 08:15
• Template-Licht (light.template) – seit 20.11.2026 08:12

Entity Watchguard – switch (2)
Nicht verfügbare Entities in `switch`:
• Steckdose Dachboden (switch.dachboden) – seit 20.11.2026 08:20
• Shelly Küche Relais 3 (switch.relay3) – seit 20.11.2026 08:15
```

**Pro Gerät**: eine Benachrichtigung für alle Domains, eine Zeile pro Gerät. Gemeldet werden nur Geräte, deren überwachte Entities *alle* nicht verfügbar sind; die Steckdose (LED läuft noch) fehlt also. Entities ohne Gerät stehen in einem eigenen Abschnitt.

```
Entity Watchguard – Geräte (2 Geräte, 1 ohne Gerät)
Nicht verfügbare Geräte:
• Flurlampe: 1 Entity (light.flur) – seit 20.11.2026 08:10
• Shelly Küche: 3 Entities (light.relay1, light.relay2, switch.relay3) – seit 20.11.2026 08:15

Nicht verfügbar, ohne Gerät:
• Template-Licht (light.template) – seit 20.11.2026 08:12
```

**Beides**: beide Arten nebeneinander.

Der **Notify-Dienst** folgt derselben Einstellung und wird nur bei Änderungen gerufen. Pro Domain schickt er eine Nachricht, wenn eine Domain ein Problem bekommt, und `light: alle Entities wieder verfügbar`, wenn sie wieder sauber ist. Pro Gerät schickt er pro Prüflauf eine Nachricht mit allem, was ausgefallen ist (Text wie oben), und eine mit allem, was zurück ist:

```
Wieder verfügbar: Shelly Küche, Template-Licht
```

**Reparatur-Hinweise** bleiben immer pro Domain, weil man sie dort pro Domain ignorieren kann.

Was nehmen: *pro Domain*, wenn du von jeder einzelnen Entity wissen willst; *pro Gerät*, wenn dich vor allem tote Hardware interessiert und du weniger, ruhigere Meldungen willst. Teilweise ausgefallene Geräte siehst du unabhängig davon immer an den Domain-Sensoren, am Gerätesensor und auf der Dashboard-Karte.

## Entities

| Entity | Typ | Beschreibung |
|---|---|---|
| `binary_sensor.entity_watchguard_<domain>` | problem | AN, wenn die Domain nicht verfügbare Entities hat. Attribute: `count`, `unavailable_entities`, `unavailable_names`, `unavailable_since`, `recovery_attempts`, `given_up_entities`, `details` (Zeilen pro Entity: `entity_id`, `name`, `since`, `attempts`, `given_up`), `status`, `truncated` |
| `sensor.entity_watchguard_<domain>_unavailable` | Anzahl | Anzahl nicht verfügbarer Entities in dieser Domain als Zustand — für Kacheln, Verlaufsdiagramme und Langzeitstatistik (Einheit `entities`, State-Class `measurement`). **Standardmäßig deaktiviert**, pro Domain aktivierbar unter Einstellungen → Geräte & Dienste → Entity Watchguard → Entities. Attribute: `domain`, `warming_up` |
| `binary_sensor.entity_watchguard_problem` | problem | AN, wenn irgendeine überwachte Domain ein Problem hat. Attribute: `affected_domains`, `unavailable_entities` |
| `sensor.entity_watchguard_unavailable_entities` | Anzahl | Summe über alle überwachten Domains, Aufschlüsselung `per_domain` in den Attributen |
| `sensor.entity_watchguard_unavailable_devices` | Anzahl | Geräte mit mindestens einer nicht verfügbaren Entity — ein ausgefallenes Gerät mit zwölf Entities zählt einmal. Attribute: `unavailable_devices` (Gerätenamen, einer pro Gerät), `fully_unavailable` (Anzahl der Geräte, bei denen jede überwachte Entity weg ist), `fully_unavailable_devices` (ihre Namen), `entities_without_device` (nicht verfügbare Entities ohne Gerät, z. B. Templates), `details` (Zeilen pro Gerät: `device_id`, `name`, `count`, `entity_ids`, `since`, `given_up`, `fully_unavailable`), `truncated`, `warming_up` |
| `sensor.entity_watchguard_last_recovery_attempt` | Zeitstempel | Diagnose |
| `button.entity_watchguard_check_now` | Button | Sofort scannen, statt auf das Prüfintervall zu warten — beendet außerdem die Startkarenz vorzeitig |
| `button.entity_watchguard_recover_now` | Button | Stufe 1 für alles gerade Nichtverfügbare, ohne die Wartezeiten |

Während der Startkarenz bleibt jeder Problemsensor `off` und meldet `status: warming_up`; die Zählsensoren bleiben bei `0`.

Die Entity- und Geräte-Listen sind bei 50 Einträgen gekappt (`truncated: true` zeigt, dass es mehr waren; `count` und die Sensorwerte bleiben immer exakt) und aus dem Recorder ausgenommen — ein großer Ausfall schreibt so nicht bei jedem Scan dieselbe lange Liste in die Datenbank.

## Dienste

- `entity_watchguard.recover_now` — sofort wiederherstellen, unabhängig von den eingestellten Wartezeiten. Optional `domain`, `entity_id` und `escalate: true`, um auch Stufe 2 auszuführen.
- `entity_watchguard.clear_notifications` — verwirft alle Benachrichtigungen und Reparatur-Hinweise dieser Integration.

## Events

Jede Wiederherstellungsaktion wird auf dem Event-Bus von Home Assistant gemeldet. So lässt sich die Recovery-Historie mit Bordmitteln aufzeichnen, zählen und als Diagramm darstellen (Automationen, Zähler, `history_stats`, Recorder) – unabhängig von den Ausfall-Datensätzen, die Watchguard verwirft, sobald eine Entity wieder da ist, und über Reloads und Neustarts hinweg. Es gibt nichts einzustellen.

| Event | Wann | Daten |
|---|---|---|
| `entity_watchguard_recovery_attempt` | Eine Wiederherstellung wurde tatsächlich ausgeführt: ein `update_entity`-Aufruf der Stufe 1 (für alle betroffenen Entities) oder ein Config-Entry-Reload der Stufe 2. Übersprungene Aktionen (Push-Integration, Abkühlzeit, Hub-Schwelle, Eintrag nicht geladen) lösen nichts aus | `operation_id`, `stage` (1/2), `trigger` (`automatic`/`manual`/`group`), `timestamp`, `entity_ids`, `config_entry_id`, `config_entry_title`, `integration_domain` (nur Stufe 2, sonst `null`), `integration_domains` (Integrationen der betroffenen Entities), `group_ids` (nur Gruppen-Neuladen), `watchguard_entry_id` |
| `entity_watchguard_recovery_result` | Ein Reload der Stufe 2 ist fertig. Stufe 1 hat kein Ergebnis, `update_entity` wird ohne Rückmeldung abgeschickt | `operation_id`, `stage`, `trigger`, `timestamp`, `config_entry_id`, `config_entry_title`, `integration_domain`, `result` (`success`/`failed`), `error`, `watchguard_entry_id` |
| `entity_watchguard_entity_recovered` | Eine Entity, für die Watchguard mindestens eine Aktion ausgeführt hat, ist wieder verfügbar (nicht bei Entities, die von selbst zurückkamen, entfernt oder ausgeschlossen wurden) | `entity_id`, `name`, `unavailable_since`, `timestamp`, `duration_seconds`, `attempts`, `stages` (tatsächlich ausgeführte Stufen), `operation_ids`, `last_operation_id`, `watchguard_entry_id` |
| `entity_watchguard_group_incident` | Ein Gruppenvorfall hat sich geändert: `detected`, `attempt`, `blocked`, `verified`, `relapsed`, `exhausted`, `self_healed`, `rearmed`, `cancelled` (Feld `event`) | `event`, `timestamp`, `config_entry_id`, `config_entry_title`, `integration_domain`, `group_ids`, `phase`, `attempts`, `max_attempts`, `outcome` (`recovered`/`partial`/`failed`/`self_healed`), `blocked`, `error`, `failing` (Entity → Grund), `watchguard_entry_id` |

`operation_id` verbindet einen Versuch mit seinem Ergebnis und mit den Entities, die danach zurückkamen. `trigger` ist `manual` beim Button *Jetzt wiederherstellen* und beim Dienst `recover_now`.

Beispiel – Reloads der Stufe 2 in einem Zähler-Helfer mitzählen:

```yaml
automation:
  - alias: Watchguard-Reloads Stufe 2 zählen
    triggers:
      - trigger: event
        event_type: entity_watchguard_recovery_attempt
        event_data:
          stage: 2
    actions:
      - action: counter.increment
        target:
          entity_id: counter.watchguard_stufe2
```

## Protokollierung

Alles landet im normalen Home-Assistant-Log unter `custom_components.entity_watchguard`:

| Stufe | Was |
|---|---|
| INFO | Entities, die nicht verfügbar werden und zurückkommen (inklusive Dauer und gelaufener Wiederherstellungsstufen), Versuche in Stufe 1 und 2 |
| WARNING | Ein Ausnahme-Muster, das kein gültiges Regex ist (es wird übersprungen) |
| ERROR | Ein fehlgeschlagener Config-Entry-Reload aus Stufe 2, mit Traceback |
| DEBUG | Wann die Startkarenz endet, übersprungene Reloads, abgeschlossene Reloads |

```yaml
logger:
  logs:
    custom_components.entity_watchguard: debug
```

## Entwicklung

```bash
pip install -r requirements_test.txt
pytest                   # Integrationstests
node tests/card/smoke.js # Karte
```

Beide laufen in der CI bei Pull Requests und bei Bedarf (`workflow_dispatch`), zusammen mit hassfest und der HACS-Prüfung.

## Hinweise

- Entities, die nicht in der Entity-Registry stehen (YAML-/Template-Entities), lassen sich nur über **Muster** oder die **Entity**-Auswahl ausnehmen; Label-, Geräte-, Bereichs-, Integrations- und Kategorie-Ausnahmen brauchen einen Registry-Eintrag.
- Stufe 2 lädt nie den eigenen Config-Entry von Entity Watchguard neu, überspringt nicht geladene Entries und hält den Cooldown ein.
- Die Push-Erkennung liest `iot_class` aus dem Manifest der Integration. Was sich nicht auflösen lässt, gilt als abfragbar — ein harmloser Dienstaufruf ist billiger als eine verpasste Wiederherstellung.
- **Es wird nichts angezeigt?** Sieh dir das Attribut `status` eines Domain-Sensors an: `warming_up` heißt, die Startverzögerung läuft noch (mit **Jetzt prüfen** beenden), `ok` bei `count: 0` heißt, es hat nichts gepasst — prüfe, ob die Domain wirklich überwacht wird und ob die Entities `unavailable` sind und nicht `unknown`.
- Template-Sensoren ersetzen: `label_entities('offline')` entspricht den Label-Ausnahmen, `rejectattr('entity_id', 'match', '.*_internet_access$')` den Muster-Ausnahmen.
