# Backlog

> Offene Punkte: bewusste Vereinfachungen, mögliche neue Funktionen, Komfortlücken, Betrieb.

**Regeln**

- IDs `BL-xx` sind stabil und werden nie umnummeriert. Erledigte Punkte bleiben stehen mit Status `DONE (Datum, Commit)` oder `DROPPED (Grund)`.
- Jeder Punkt nennt seine Quelle (`Datei:Zeile`, Doku-Abschnitt oder Entscheidung).
- Wer bewusst vereinfacht (`ponytail:`-Kommentar im Code) oder etwas verschiebt, trägt es hier ein, nicht nur im Code.
- Ein Punkt hier ist noch kein Auftrag.

Status: `OPEN`, `DONE`, `DROPPED`. Aufwand grob: S (Stunden), M (ein Tag), L (mehrere Tage).

## 1. Technik (bewusste Vereinfachungen)

| ID | Punkt | Quelle | Wann nötig | Aufwand | Status |
|---|---|---|---|---|---|
| BL-01 | `GET …/turns` (`TurnLog.recent`) liest bei jedem Aufruf alle Zugdateien; Index oder Rückwärtslesen der neuesten Dateien | `backend/app/application/turn_service.py:351` | Kampagnen mit Tausenden Zügen | S | OPEN |
| BL-02 | `state.json` und `campaign.json` sind zwei atomare Schreibvorgänge; ein Absturz dazwischen lässt die alte Versionsnummer stehen (kein Datenverlust) | `backend/app/persistence/repository.py:209` | sobald es einmal auftritt; sonst mit SQL (Architektur §8.5) | M | OPEN |
| BL-03 | Locks nur im Prozess, genau ein Backend-Prozess angenommen | `repository.py:94`, `campaign_service.py:375`, Architektur §8.2 | mehrere Worker oder Instanzen | M | OPEN |
| BL-04 | Eine tiefe Kopie des Zustands pro Vorschlag | `backend/app/ai/proposals.py:781` | große Spielstände, messbar langsamer Zug | S | OPEN |
| BL-05 | Log-Redaktion durchsucht `os.environ` pro Logzeile | `backend/app/core/logging.py:36` | hohes Logvolumen | S | OPEN |
| BL-06 | Größenlimit nur über angegebene `Content-Length`; ein Körper ohne Länge (chunked) wird ganz gelesen (nginx begrenzt im Docker-Betrieb auf 16 MiB) | `backend/app/main.py:132` | Betrieb ohne Proxy | S | OPEN |
| BL-07 | Retry-Zählung nimmt an, dass alle Retries verbraucht wurden (LiteLLM meldet sie nicht) | `backend/app/ai/gateway.py:579` | genaue Kostenstatistik | S | OPEN |
| BL-08 | Prompt-Debuglog: eine Datei pro UTC-Tag, ohne Größengrenze (nur bei `AI_DEBUG_LOG_PROMPTS=true`) | `backend/app/ai/gateway.py:484` | längeres Debuggen | S | OPEN |
| BL-09 | Bild-Upload prüft Signatur und Struktur, dekodiert nicht neu (Pillow wäre stärker, neue Abhängigkeit) | `backend/app/persistence/images.py:22` | Bilder aus fremden Quellen | S | OPEN |
| BL-10 | Fertige Züge halten ihre Events für späte Abonnenten im Speicher (max. 100) | `turn_service.py:444` | Speicherverbrauch bei langen Sitzungen | S | OPEN |
| BL-11 | Ein auf Eingabe wartender Zug hält das Kampagnen-Lock bis zu 15 min | `turn_service.py:91` | parallele Aktionen in derselben Kampagne | M | OPEN |
| BL-12 | Ereignisse während einer Reise werden bei der Ankunft ohne Zugbudget aufgelöst (nur `max_event_resolutions` begrenzt) | `campaign_service.py:1061` | Kostenkontrolle bei langen Reisen | S | OPEN |
| BL-13 | Würfelsyntax ohne Reroll und explodierende Würfel | `backend/app/domain/rules/dice.py:60` | eine Vorlage braucht sie | S | OPEN |
| BL-14 | Bedürfnisleisten: `relative_to_level` nicht umgesetzt (in keiner mitgelieferten Leiste aktiv) | `backend/app/domain/characters/needs.py:158`, [rules.md §11](rules.md) | eigene Leisten mit Level-Bezug | S | OPEN |
| BL-15 | Verlauf rendert alle geladenen Einträge (200), nicht virtualisiert | `frontend/src/features/adventure/StoryLog.tsx:32` | gemessen langsamer Verlauf | M | OPEN |
| BL-16 | Smoke-Tests pausieren fest 4 s statt `Retry-After` zu lesen | `backend/tests/smoke/test_external_ai.py:43` | Rate-Limits beim Provider | S | OPEN |
| BL-17 | JSON-Logs mit Healthcheck-Anfragen alle 30 s (eine Zeile je Prüfung) | `compose.yaml`, `app/main.py` Request-Log | Logvolumen stört | S | OPEN |
| BL-18 | Compose nur unter macOS getestet (Linux: `extra_hosts` mit `host-gateway`, ARM/x86) | Architektur §13 | Betrieb unter Linux | S | OPEN |
| BL-19 | Neustart-Persistenz ist per Befehl geprüft, nicht als automatischer E2E-Test gegen Docker | README „Docker“ | CI gegen Docker | S | OPEN |
| BL-54 | Kontingent wichtiger NPCs zählt nach aktuellem Aufenthaltsort; wer weggewandert ist, gibt einen Platz frei (keine Heimatregion) | `backend/app/ai/proposals.py:1388` | Regionen füllen sich sichtbar mit wichtigen NPCs | S | OPEN |
| BL-55 | Listen mit Index als React-Key (Zeilen ohne eigenen Zustand) | `frontend/src/design/forms/ListEditor.tsx:28`, `frontend/src/features/character/ValueTable.tsx:73`, `frontend/src/features/items/WorkbenchDialog.tsx:82` | Zeilen bekommen eigenen Zustand oder werden umsortiert | S | OPEN |
| BL-56 | Unbekannte künftige Fehlercodes fallen auf den englischen `title` zurück statt auf einen übersetzten Text | `frontend/src/api/client.ts:67`, `frontend/src/features/adventure/useTurn.ts:70` | das Backend führt neue Fehlercodes ein | S | OPEN |
| BL-57 | Test-Fixtures bilden nur die gelesenen Felder ab (Akteur, Ort, Slots, Weltprofil, Kampagnenregeln) | `frontend/src/test/renderApp.tsx:46`, `:107`, `frontend/src/features/world-profiles/WorldProfiles.test.tsx:23`, `frontend/src/features/rules/RulesPage.test.tsx:9`, `frontend/src/features/new-game/NewGamePage.test.tsx:31` | eine Komponente liest weitere Felder; ggf. Fixtures aus `openapi.json` erzeugen | S | OPEN |
| BL-58 | Fünf Quelldateien über 800 Zeilen: `commands.py` (1706), `proposals.py` (1627), `campaign_service.py` (1139), `turn_service.py` (1136), `api/v1/campaigns.py` (925); nach Fachbereich aufteilen, ohne Verhalten zu ändern | `backend/app/domain/commands.py`, `backend/app/ai/proposals.py`, `backend/app/application/campaign_service.py`, `backend/app/application/turn_service.py`, `backend/app/api/v1/campaigns.py` | Wartbarkeit, Reviews, parallele Arbeit | M | OPEN |
| BL-59 | Keine CI: Backend-, Frontend- und E2E-Suite laufen nur lokal (Push auf `main` ohne automatische Prüfung); ein Vitest-Test wackelt gelegentlich unter Last | README „Tests“ | vor weiterer Arbeit auf `main`, mehrere Beitragende | M | OPEN |
| BL-60 | Kein Monitoring: nur JSON-Logs; keine Metriken (Zuglatenz, KI-Fehlerquote, Reparaturen pro Aufruf, Kosten), kein Alerting | Architektur §11 | Betrieb über längere Zeit oder für mehrere Nutzer | M | OPEN |
| BL-65 | Gelegenheitsangriffe ohne Positionen und Reichweite: jeder Gegner im Kampf zählt | `backend/app/application/combat_round.py:94` | eine Karte mit Positionen oder Reichweite pro Waffe | M | OPEN |
| BL-66 | Ein Kampf, der in der Erzählung, durch Begleiter oder einen Hinterhalt im NPC-Abschnitt beginnt, läuft ab dem Spieler weiter; schnellere Gegner handeln in Runde 1 erst nach seiner Aktion | `backend/app/application/turn_service.py` (NPC-Abschnitt) | wenn Spieler es als unfair empfinden; dann vor der Aktion würfeln | M | OPEN |
| BL-67 | Regelangriffe (Gegner ohne Planeintrag, Gelegenheitsangriffe) nutzen nur die geführte Waffe, ohne Angriffsfertigkeit und Schadensattribut | `backend/app/domain/initiative.py` (`default_attack`) | wenn Regelangriffe zu schwach wirken | S | OPEN |
| BL-63 | Referenzordner `legacy/` (137 MB) entfernen: den Spielstand-Korpus der Tests nach `backend/tests/fixtures/` übernehmen, Code-Kommentare mit Verweisen darauf bereinigen | `backend/tests/legacy_fixtures/`, `backend/app` | kleineres Repository, schnellere Klone | M | OPEN |

## 2. Neue Funktionen

| ID | Punkt | Quelle | Aufwand | Status |
|---|---|---|---|---|
| BL-20 | **Gerüchtesystem** (Details §2.1): Hörensagen über Orte, Personen und Ereignisse, die der Spieler nicht selbst sah | Seite „Neuigkeiten“ | M–L | OPEN |
| BL-21 | Initiative und explizite Kampfrunden (Details §2.1) | Kampf | L | DONE (2026-10-25, Initiative nach D&D 5e, Regeln §14.1) |
| BL-22 | Undo des letzten Zuges über Snapshots (Details §2.1) | Spielstände | M | OPEN |
| BL-23 | Spieler-Journal und Chronik (Details §2.1) | Story-Tools | M | OPEN |
| BL-24 | Mechanische Fähigkeiten (Kosten, Wirkung); heute sind Fähigkeiten erzählerisch und ohne eigene Stufe (sie wachsen mit der Figur); Magie ist immer ein Zauber (mit Manakosten, ebenfalls ohne eigene Stufe) | Charakter | L | OPEN |
| BL-25 | Versteckte Gegenstände, Kulissen und Ausgänge mit Entdeckungsprobe (Details §2.1) | `backend/app/domain/hiding.py` | M | OPEN |
| BL-26 | Szenenillustration als Kernfeature | Bilder | M | OPEN |
| BL-27 | Benutzerkonten und Login (vorbereitet: `owner_id`, `current_user()`) | Architektur §15 | L | OPEN |
| BL-28 | SQL-Persistenz (`CampaignRepository` vorbereitet) | Architektur §8.5 | L | OPEN |

### 2.1 Details

**BL-20 Gerüchtesystem**
- *Vorhanden:* Seite „Neuigkeiten“ (`GET …/world-news`): was der Spieler **gesehen** hat (NPCs kommen und gehen) und was er **bei der Rückkehr gehört** hat (Berichte über Offscreen-Ereignisse an diesem Ort). Zufallsereignisse mit Gerüchte-Seeds.
- *Fehlt:* Hörensagen über Orte, Personen und Ereignisse, die der Spieler nie selbst erlebt hat, z. B. von NPCs in Gasthäusern, gegen Bezahlung oder als Aufhänger für Quests.
- *Offene Fragen:* Woher kommen Gerüchte (Offscreen-Ereignisse, Fraktionen, Mysterien, Plotnotizen)? Dürfen sie falsch sein? Wie wird verhindert, dass dasselbe Gerücht ständig wiederkehrt? Eigene Seite oder Teil der Neuigkeiten? Kosten (KI-Aufrufe)?

**BL-21 Initiative und Kampfrunden** – erledigt 2026-10-25
- Initiative `W20 + Geschicklichkeitsbonus` einmal pro Kampf, feste Reihenfolge mit Rundenzähler, Begleiter in eigenen Plätzen, schnellere Gegner vor dem ersten Angriff des Spielers, Hinterhalte in beide Richtungen, Überraschung (2014, Option 2024), Vorteil für Unsichtbare, Gelegenheitsangriffe, Rückzug, Bereithalten, Regelangriffe als Rückfall, Kampfdauer als Spielzeit; Anzeige als Initiativeleiste und Initiativekarte. Regeln §14.1; Grenzen BL-65 bis BL-67.

**BL-22 Undo des letzten Zuges**
- *Vorhanden:* ein Autosave-Snapshot vor jedem Zug (rotierend, Standard: die letzten 20), Wiederherstellen eines Snapshots (`POST …/snapshots/{sid}/restore`, Seite „Spielstände“), vorher automatisch `pre-restore`.
- *Fehlt:* ein Knopf „letzten Zug rückgängig“ in der Abenteuer-Ansicht, der genau den letzten Zug samt Verlauf, Würfen und Hintergrundjobs zurücknimmt, ohne den Umweg über die Snapshot-Liste.
- *Offene Fragen:* Nur der letzte Zug oder mehrere? Was ist mit bereits gelaufenen Hintergrundjobs und KI-Kosten? Im normalen Modus erlaubt oder nur im Spielleitermodus (Schummelschutz)?

**BL-23 Spieler-Journal und Chronik**
- *Vorhanden:* Story-Tools (Einträge mit Filter, Szenenzusammenfassungen, geplante Ereignisse; Mysterien und Plotnotizen nur im Spielleitermodus), Export als Markdown/JSON, Quest-Seite, Neuigkeiten, Statistik. Das sind Werkzeuge und Rohdaten, keine lesbare Erzählung für den Spieler.
- *Gemeint:* eine **spoilerfreie Spieler-Ansicht** zum Wiedereinsteigen: die bisherige Geschichte in Kapiteln (aus den Szenenzusammenfassungen), besuchte Orte, getroffene Personen, erledigte und offene Quests, Entdeckungen, gelernte Fähigkeiten und Zauber.
- *Offene Fragen:* Worin unterscheidet es sich genau von Story-Tools und Export? Automatisch erzeugt oder vom Spieler ergänzbar (eigene Notizen)? Braucht es zusätzliche KI-Aufrufe (z. B. Kapitelzusammenfassungen)?

**BL-25 Versteckte Gegenstände, Kulissen und Ausgänge**
- *Vorhanden:* versteckte **Figuren**: automatische Wahrnehmungsprobe beim ersten gemeinsamen Ort, Suchen, Aufdecken durch Angriff (`backend/app/domain/hiding.py`).
- *Fehlt:* versteckte **Gegenstände, Kulissen und Ausgänge** (geheime Tür, verborgene Truhe). Idee: Schwierigkeit als Stufe statt fester DC, eine automatische Probe beim ersten Betreten, Aufdecken durch spätere Erzählung, jeder Ort behält einen sichtbaren Ausgang.
- *Offene Fragen:* Erneute Probe bei späterem Suchen? Wie viel erzeugt die KI bei der Ortsgenerierung versteckt?

## 3. Weitere Funktionen

| ID | Funktion | Aufwand | Status |
|---|---|---|---|
| BL-30 | Präfix `\`: Prompt ohne Spielkontext (braucht einen Debug-Modus) | S | OPEN |
| BL-31 | Regionsgeheimnisse | M | OPEN |
| BL-32 | KI-Itemsuche und Item-Kombinierer | M | OPEN |
| BL-33 | Start mit der zuletzt gespielten Kampagne | S | OPEN |
| BL-34 | Multimodal/Vision: aus einem hochgeladenen Bild ein Setting oder einen Ort erzeugen | M | OPEN |
| BL-35 | Gestufte Prompt-Programme für sehr kleine Modelle | L | OPEN |
| BL-36 | Slop-Reduktion per Logprob-Rewind (braucht Logprobs vom Provider) | L | OPEN |
| BL-37 | OAuth-Refresh-Token-Authentifizierung am Provider | S | OPEN |
| BL-38 | Bildvarianten nach Jahreszeit, Wetter, Licht | M | OPEN |
| BL-39 | ComfyUI-Workflows und Presets für Bilder | M | OPEN |
| BL-61 | Wartung mit KI: Plot-Zusammenfassung und -Erweiterung auf Knopfdruck, Ton-Bewertung, Mystery-Auflösung, fehlende Reisezeiten und Fertigkeiten nachtragen | M | OPEN |
| BL-62 | Datenreparatur und Debug-Befehle (Wege reparieren, verwaiste Orte, Regex-Ersetzen); heute ersetzt durch Invarianten und strikte Validierung beim Laden | M | OPEN |

## 4. Komfort und Oberfläche

| ID | Punkt | Quelle | Aufwand | Status |
|---|---|---|---|---|
| BL-40 | Handelsdialog zeigt keine eigenen Summen, nur Stückpreise und die Abrechnung des Backends | README „Bekannte Einschränkungen“ | S | OPEN |
| BL-41 | Tooltips nur an Namen in der Szene, nicht im Erzähltext | README | M | OPEN |
| BL-42 | Wurfkarten nur für die letzten 50 Züge | README | S | OPEN |
| BL-43 | Neue NPCs aus einem Zug sind zunächst schlicht, volle Werte nur per Hintergrundjob | README | M | OPEN |
| BL-44 | LCP mobil (simuliertes 4G) 3,3 s über dem Budget von 2,5 s; das Budget gilt für Desktop (0,7 s), mobil wird nur berichtet | README, `frontend/scripts/lighthouse.mjs` | M | OPEN |
| BL-45 | Papierkorb wird nie geleert (Absicht: die App löscht nie endgültig); ggf. UI zum Leeren | README | S | OPEN |
| BL-46 | Fahrzeug-Generierung ohne eigene UI (nur über die Regionsgenerierung) | Architektur §10 | S | OPEN |
| BL-64 | Weltprofilfelder werden gespeichert, aber nicht ausgewertet: `tonal_scale` (`system.j2` erwartet sie, `context.py:system_prompt` reicht sie nicht durch), `difficulty`, `currency_notes`, `character_instructions`, `default_skills`, `module_label`, `implant_label`, `image_prefix_*`, Kalender `day_length_minutes`. Der Editor sagt das im Hinweis („wird derzeit noch nicht ausgewertet“) | `backend/app/domain/world/profile.py`, `frontend/src/i18n/locales/*/common.json` (`worldProfiles.help`) | M | DONE (2026-10-25, Commit siehe Git-Log: Werte gehen in Prompts, Bildprompt, Skill-Liste und Anzeige) |

## 5. Betrieb und offene Prüfungen

| ID | Punkt | Quelle | Status |
|---|---|---|---|
| BL-50 | Bild-Smoke mit einem echten Bild-Provider (Bilder sind bisher nur mit der Fake-KI getestet) | README „Bekannte Einschränkungen“ | OPEN |
| BL-51 | Modellwahl: `z-ai/glm-5.3-flash` ist sehr langsam und startete im letzten Lauf kein neues Spiel; `nvidia/nemotron-3-ultra-550b-a55b` lief flüssig und sollte erster Eintrag in `AI_PROVIDERS` sein | [ai-provider-notes.md](ai-provider-notes.md) | OPEN |
| BL-52 | NVIDIA-Key rotieren | Betrieb | OPEN |
| BL-53 | Das Volume `ai_rpg_data` enthält die Testkampagne „Valley Days“ (dazu ihre Kopie im Papierkorb); vor echtem Spielen ggf. löschen | Betrieb | OPEN |
