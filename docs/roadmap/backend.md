# Backend-Roadmap

> Status: **B0–B8 abgeschlossen (S01–S14, S22–S41, S43–S46, S49, Stand 2026-10-14).** Das Backend ist vollständig im Backend-Anteil; als Nächstes das Frontend ab F0 (S15), danach S42 (F6).
> Grundlagen: [Architektur](../architecture.md) und [Feature-Parität](../feature-parity.md). Die Feature-IDs (FP/TI/NF) verweisen auf das Inventar.

## Reihenfolge und Begründung

```mermaid
flowchart LR
  B0[B0 Gerüst] --> B1[B1 Domänenkern<br/>Regeln & Charaktere]
  B1 --> B2[B2 Zustand, Persistenz,<br/>Legacy-Testkorpus]
  B0 --> B3[B3 KI-Gateway offline]
  B3 --> B4[B4 Externer KI-Smoke<br/>freigabepflichtig]
  B2 --> B5[B5 Kernschleife P0 + API v1]
  B4 --> B5
  B5 --> B6[B6 Systeme P1]
  B6 --> B7[B7 Systeme P2]
  B7 --> B8[B8 Härtung & Paritätsabnahme]
  B8 --> I[I Integration & Docker<br/>gemeinsam mit Frontend]
```

Warum diese Reihenfolge:

- **Regeln zuerst (B1):** Sie sind deterministisch, ohne I/O und am besten testbar, und auf ihnen baut alles andere auf.
- **Der Legacy-Testkorpus liegt früh (B2):** Es gibt keine Nutzer-Spielstände (F-01). Die 28 realistischen Legacy-Spielstände aus den Testdaten zeigen aber, ob unser abgeleitetes Datenmodell echte Welten abbilden kann, bevor Endpunkte darauf aufbauen.
- **Der Externe Smoke-Test (B4) kommt vor dem Zugablauf (B5):** Die tatsächlichen Fähigkeiten des Testmodells (JSON-Treue, Kontextgröße, Rate-Limits) beeinflussen das Prompt-Design. B4 braucht eine eigene Freigabe, weil es externe Aufrufe auslöst.
- **Phasen zusammengelegt:** Die im Auftrag vorgesehenen Phasen 2 und 3 (Backend-Grundlagen und Backend-Parität) entsprechen hier B0–B4 und B5–B8. Docker und Integration (Auftrag Phase 6) sind Phase **I** am Ende. Ein minimales Dockerfile entsteht aber schon in B0, damit Build-Probleme früh auffallen.

## Gemeinsame Definition of Done (gilt für jede Phase)

1. Alle Akzeptanzkriterien der Phase sind durch Tests oder reproduzierbare Befehle nachgewiesen.
2. `uv run pytest` ist grün. `ruff check` und `mypy` (strict für `app/domain`) sind fehlerfrei.
3. Kein Test braucht Netzwerk, außer Tests mit dem Marker `external_ai`.
4. Jedes betroffene Feature hat einen Test mit `@pytest.mark.feature("FP-xxx")`. Erst dann wird `feature-parity.md` auf `MIGRATED` gesetzt.
5. Die Dokumentation ist aktualisiert: Architektur bei Abweichungen, README-Status, Paritätsstatus.
6. Es gibt keine bekannte schwere Regression, und keine Secrets in Code, Logs, Fixtures oder Commits.
7. Am Ende jeder Phase steht ein Kurzbericht mit erledigten Punkten, Testergebnissen (Zahlen) und offenen Punkten.

---

## B0 – Projektgerüst und Qualitätsbasis

| Feld | Inhalt |
|---|---|
| **Ziel** | Lauffähiges, leeres FastAPI-Projekt mit Konfiguration, Logging, Fehlerformat und Testinfrastruktur. |
| **Umfang** | TI-01 (Schichtenstruktur), TI-06 (sichere Defaults: Bind, Origin-Prüfung), TI-13 (Verhaltenstests statt Quelltext-Slices). `backend/pyproject.toml` (uv), `app/main.py`, `core/settings.py`, `core/errors.py`, `core/logging.py`, `api/v1/health.py`, Testgerüst, `backend/Dockerfile` (minimal), `.env.example`-Abgleich. |
| **Module** | `core`, `api/v1/health` |
| **Voraussetzungen** | Freigabe von Phase 1. Python 3.12 und uv sind lokal verfügbar (wird in B0 geprüft und dokumentiert). |
| **Abhängigkeiten** | – |

**Schritte**

1. Projektstruktur gemäß Architektur §5 anlegen.
2. `Settings` aus der Umgebung lesen (`DATA_DIR`, `APP_ENV`, `ALLOWED_ORIGINS`, KI-Variablen). Unbekannte Werte werden mit einer klaren Meldung abgelehnt.
3. Problem-Details-Handler und Fehlercode-Enum anlegen.
4. JSON-Logging mit `request_id`-Middleware und Redaktionsfilter.
5. `GET /api/v1/health` liefert `{status, version, data_dir_writable, ai}`.
6. Skripte für `pytest`, `ruff` und `mypy` einrichten und in der README dokumentieren.

**Tests**

- Health-Endpunkt.
- Fehlerformat bei 404 und 422.
- Redaktionsfilter: Ein Kanarien-Key in `AI_PROVIDERS` erscheint nicht im Log-Output (seit der Umstellung nach B1: `api_key` im Provider-Eintrag).
- Settings-Validierung.

**Akzeptanzkriterien**

- `uv run uvicorn app.main:app` startet.
- `/api/v1/health` liefert 200.
- `/api/v1/openapi.json` ist erreichbar.
- Alle Tests sind grün.
- `docker build backend` ist erfolgreich.

**Risiken**

- Python- oder uv-Version auf dem Host. Gegenmaßnahme: Versionen in der README festhalten.

**DoD:** wie oben; zusätzlich ist der Start ohne `.env` möglich (`ai: "unconfigured"`).

**Ergebnis (S01, 2026-10-11):** alle Akzeptanzkriterien erfüllt, Nachweise in `docs/progress.md`. Abweichungen:

- `uvicorn` als Laufzeitabhängigkeit ergänzt (für `uv run uvicorn` zwingend).
- API-Tests über `httpx.ASGITransport` mit dem `anyio`-Plugin statt `pytest-asyncio`.
- `mypy --strict` für das ganze Paket statt nur für `domain/`.
- `app/ai/providers.py` (nur `ProviderConfig` und Status) entsteht schon hier, weil `/health` zwischen `unconfigured`, `configured` und `misconfigured` unterscheiden muss.
- Zusätzliche Fehlercodes `method_not_allowed`, `origin_not_allowed`, `http_error` (Architektur §9.1).

---

## B1 – Domänenkern: Regeln und Charaktere

| Feld | Inhalt |
|---|---|
| **Ziel** | Reine, deterministische Spielregeln mit vollständiger Testabdeckung, ohne I/O. |
| **Umfang** | FP-003, FP-004, FP-031, FP-032 (Registry), FP-033, FP-035, FP-036, FP-037, FP-038, FP-039, FP-042 (Mengenlogik), FP-043 (Slots), FP-095 (Treffer und Schaden), TI-04, TI-08 (BUG-01 bis 07). |
| **Module** | `domain/rules/*`, `domain/characters/*`, `domain/defs` |
| **Voraussetzungen** | B0. Entscheidung E-04 (Regelkorrekturen) ist bestätigt oder es gilt der Default. |
| **Abhängigkeiten** | Definitionsdateien werden aus `legacy/defs/*.yaml` **kopiert**, das Original bleibt unverändert. Die Herkunft wird im Dateikopf vermerkt. |

**Schritte**

1. `rng.py`: Seed-RNG mit serialisierbarem Zustand.
2. Formel-Auswertung: sicherer Ausdrucksparser ohne `eval`, mit den Funktionen und Variablen aus `utils/formula-utils.js`.
3. Proben, Ergebnisgrade und kritische Schwellen.
4. `Actor`-Modell; Attribute und Skills mit Modifikatorquellen.
5. Gesundheit, XP und Level.
6. Statuseffekte mit Tick und Ablauf.
7. Bedürfnisleisten (datengetrieben).
8. Inventar- und Ausrüstungsregeln.
9. Kampfformeln.

**Tests**

- Unit-Tests pro Regel, mit Tabellen aus den Legacy-Tests übernommen, wo diese grün waren.
- Regressionstests gegen BUG-01 bis BUG-07.
- Property-Tests: Inventarmengen bleiben erhalten; Zeit läuft monoton.

**Akzeptanzkriterien**

- Jedes Feature des Umfangs hat mindestens einen Test mit seiner FP-ID.
- Abdeckung von `app/domain/rules` und `app/domain/characters` ≥ 90 % (Zeilen).
- `mypy --strict` ist fehlerfrei.

**Risiken**

- Ungeklärte Legacy-Semantik, z. B. Statuseffekte und maximale Gesundheit, wo 4 Legacy-Tests rot sind. Gegenmaßnahme: dokumentierte Entscheidung in `docs/rules.md` (wird in B1 angelegt), nicht raten.

**DoD:** wie oben; `docs/rules.md` beschreibt alle Formeln.

**Stand S02 (2026-10-11):** Schritte 1–3 umgesetzt (`rules/dice.py`, `rules/formulas.py`, `rules/checks.py`), Abdeckung `app/domain/rules` 99 %. Abweichungen:

- Der Seed-RNG liegt in `domain/rules/dice.py` statt in `core/rng.py`: Die Domäne darf `random` nicht importieren, und SplitMix64 braucht kein `random`.
- Der DC wird aufgerundet (`ceil`). Bei ganzzahligen Werten ist das gleichwertig zur Legacy-Logik (`docs/rules.md` §4.1).
- Property-Tests ohne `hypothesis`, mit dem eigenen Seed-RNG.

**Stand S03 (2026-10-11):** Schritte 4–5 umgesetzt (`characters/actor.py`, `attributes.py`, `skills.py`, `rules/progression.py`, `domain/defs/`), Abdeckung `rules` + `characters` 99 %. Abweichungen:

- `Actor` enthält in B1 nur die regelrelevanten Felder; das vollständige Modell mit allen Feldern aus §A.1 und der Roundtrip gegen Legacy-Fixtures folgen in B2 (dort wird der Fixture-Loader gebaut). FP-030 bleibt deshalb `PLANNED`.
- Modifikatoren aus Ausrüstung und Ort werden als Liste übergeben; die Gegenstands- und Ortsmodelle entstehen in B2.
- Der ID-Typ liegt in `domain/ids.py` statt `core/ids.py`, damit die Domäne nicht von `core` abhängt.
- Party-XP: jedes Mitglied bekommt den Originalbetrag, skaliert mit dem eigenen Level (`docs/rules.md` §9).

**Stand S04 (2026-10-11), Phase B1 abgeschlossen:** Schritte 6–9 umgesetzt (`characters/status_effects.py`, `needs.py`, `ticks.py`, `inventory.py`, `gear.py`, Tod/Kampfunfähigkeit in `actor.py`, `rules/combat.py`). Abdeckung `rules` + `characters` 99,5 %, `mypy --strict` für `app/domain` grün. Alle Akzeptanzkriterien erfüllt (Nachweise im Bericht `docs/reports/2026-10-11-S04-effekte-beduerfnisse-inventar-kampf.md`). Abweichungen:

- Tod und Kampfunfähigkeit als Flags statt als Statuseffekte mit englischem Text (F-04).
- Inventar als Zuordnung Gegenstands-ID → Stapelgröße; die Gegenstandsmodelle selbst entstehen in B2.
- Währung lehnt Überziehen ab statt auf 0 zu kappen; unbekannte Kampfwirksamkeit ist ein Fehler statt Faktor 1.
- FP-039, FP-042, FP-043, FP-095 bleiben `PLANNED` mit nachgewiesener Basis: Ihre Akzeptanzkriterien verlangen auch Szenarien, KI-Pfade oder Modelle aus späteren Phasen.

---

## B2 – Spielzustand, Persistenz, Legacy-Testkorpus

| Feld | Inhalt |
|---|---|
| **Ziel** | Vollständiges, aus dem Altprojekt abgeleitetes und verbessertes `GameState`-Modell, sichere Dateipersistenz, Snapshots, Migrationen; Validierung des Modells gegen 28 Legacy-Spielstände. |
| **Umfang** | Domänenmodelle für Welt, Items und Story (Datenteil von FP-060–097), `domain/state.py`, `domain/commands.py` (Grundgerüst), Datenteil von FP-180 bis FP-182 (Modul-Slots, Implantat-Slots, gelernte Zauber), FP-100, FP-101, FP-102, FP-104, TI-02, TI-11, TI-12 (Testkorpus), TI-15 (Sprachfeld und sprachneutrale Typen), NF-06. |
| **Module** | `domain/*` (Modelle), `persistence/*` |
| **Voraussetzungen** | B1. |
| **Abhängigkeiten** | Fixtures aus `legacy/tests/followup_api_playtest/fixtures/*/save` (27 Stück) und `legacy/tests/e2e/fixtures/playthrough_save_start`, **nur lesend**. |

**Schritte**

1. Pydantic-Modelle für alle persistierten Entitäten anlegen (Feldlisten: Paritätsdokument §15).
2. `GameState` mit Invarianten-Prüfung:
   - Referenzen existieren;
   - Ausgänge sind konsistent;
   - jeder Ort gehört zu genau einer Region.
3. `json_store`:
   - atomares Schreiben (temp, fsync, replace, fsync des Verzeichnisses);
   - Pfadvalidierung;
   - Fehler `campaign_corrupt`.
4. `CampaignRepository`: list, load, save, snapshot, restore, delete. `delete` verschiebt in `trash`.
5. Migrationskette mit `schema_version = 1`.
6. `legacy_fixtures` (nur Tests):
   - liest die Formate 1.0–1.2 und überführt sie ins neue Modell;
   - zeigt damit Lücken im Modell auf. Jede Lücke wird entschieden: ins Modell aufnehmen oder begründet weglassen (Liste in `docs/data-model.md`, wird in B2 angelegt);
   - Mod-Felder (`modState`, Extension-Felder) werden auf die neuen Kernfelder für Module, Implantate und Zauber abgebildet, soweit vorhanden;
   - `gameConfigOverride.yaml` wird ignoriert (SEC-03).
7. `language` (BCP-47) an Kampagne und Weltprofil anlegen. Spielzeit als `{day_index, minute}`.

**Tests**

- Roundtrip `state → JSON → state` ist identisch.
- Atomarität: Abbruch zwischen Schreiben und `replace` (gemockt) hinterlässt den alten Stand intakt.
- Pfade wie `../`, absolut, Unicode-Tricks werden abgewiesen.
- Rotation der Snapshots.
- Restore.
- **Laden aller 28 Legacy-Fixtures:** Es gelingt, die Invarianten gelten, die Zahlen für Akteure, Dinge und Orte stimmen mit `metadata.json` überein. Danach läuft ein Roundtrip über den neuen Store.
- Der Loader verändert die Quelldateien nicht (Hash-Vergleich vorher und nachher).

**Akzeptanzkriterien**

- 28 von 28 Fixtures werden geladen. Bewusste Abweichungen des neuen Modells stehen in `docs/data-model.md`.
- Kein Test schreibt außerhalb von `tmp_path`.

**Risiken**

- Legacy-Daten können Inkonsistenzen enthalten (doppelte Exit-Speicherung, Mod-Felder). Gegenmaßnahme: Der Loader repariert nur dokumentierte Fälle und meldet den Rest, statt still zu verwerfen.
- Größe der Spielstände: maximal 4,3 MB in den Fixtures. Ist das Schreiben pro Zug zu langsam (> 100 ms), wird der Verlauf ausgelagert (A-03).

**DoD:** wie oben; die README beschreibt Backup und Wiederherstellung.

**Ergebnis (S05–S07, 2026-10-12), Phase B2 abgeschlossen:** alle Akzeptanzkriterien erfüllt (Nachweise in `docs/progress.md`): 28/28 Legacy-Spielstände geladen, Zahlen = `metadata.json`, Quell-Hashes unverändert, kein Test schreibt außerhalb von `tmp_path` (Session-Prüfung), alle Abweichungen des Modells in `docs/data-model.md` §4–§6. Abweichungen von der Planung:

- `domain/commands.py` (Grundgerüst) entfällt in B2. Es gibt noch keinen Command-Typ; ein leeres Gerüst wäre eine ungenutzte Abstraktion (`AGENTS.md` §12). Commands entstehen mit den ersten Zustandsänderungen in B5.
- Der Legacy-Loader liegt unter `backend/tests/legacy_fixtures/` statt `app/persistence/legacy_fixtures.py`. So ist „nur in Tests importierbar“ strukturell erzwungen, und er landet nicht im Image.
- FP-104 (Weltprofile persistieren, `SettingsRepository`) gehörte nicht zu den Sessions S05–S07 und bleibt bei B6 (dort ohnehin im Umfang). In B2 steckt das Weltprofil als Kopie im Spielzustand.
- TI-11: In B2 nur die optimistische Sperre (`expected_version`). Der Lock pro Kampagne und idempotente Zug-IDs gehören zum Zugdienst (B5).
- Repository: `list_campaigns` statt `list` (kollidiert sonst mit dem Typ `list`), zusätzlich `create`, `save(campaign_id, state, expected_version)`. Snapshot-IDs `<seq>-t<turn>-<reason>` mit Bindestrichen, damit sie dem ID-Muster für API-Pfade genügen. Aus der Rotation fallende Snapshots wandern in den Papierkorb statt gelöscht zu werden.
- `campaign_corrupt` wird mit HTTP 500 gemeldet (Fehler im gespeicherten Zustand, kein Clientfehler).
- Zusätzlich: Gespeicherter Zustand wird immer mit `strict=True` gelesen. Lax würde Pydantic `"1.000"` als 1 lesen (TI-15).
- Gemessen: größter Spielstand 1,4 MB, Speichern ca. 33 ms, Laden ca. 36 ms. Die Auslagerung des Verlaufs (A-03) ist nicht nötig.

---

## B3 – KI-Gateway (offline vollständig getestet)

| Feld | Inhalt |
|---|---|
| **Ziel** | Austauschbare, sichere KI-Schicht über LiteLLM. Fehlerbehandlung, Retries, Budget, strukturierte Ausgaben, Prompt-Rendering. |
| **Umfang** | FP-110, FP-111, FP-112, FP-113, FP-114, FP-115, FP-116, FP-117, FP-119, FP-125, TI-05, TI-09, TI-10. |
| **Module** | `ai/*`, `core/settings` |
| **Voraussetzungen** | B0. B1 und B2 sind nicht nötig, diese Phase läuft parallel. |
| **Abhängigkeiten** | Paket `litellm` (Version gepinnt). Prompt-Quellen in `legacy/prompts/`. |

**Schritte**

1. `providers.py`: `AI_PROVIDERS` und `AI_ROUTES` parsen und validieren (Architektur §7.1). Daraus die Router-Konfiguration bauen. Selbstgehostete Einträge ohne Key (z. B. `ollama/...`, `openai/...` mit `api_base`) werden unterstützt.
2. `LiteLLMGateway`:
   - `complete_text`, `stream_text`, `complete_structured`;
   - Mapping der LiteLLM-Exceptions auf die `AIError`-Hierarchie;
   - Erfassung von Usage und Kosten;
   - Timeouts.
3. `FakeGateway`:
   - Skriptdatei mit Antworten und Fehlern pro `purpose`;
   - prüft, ob das Skript vollständig verbraucht wurde (wie die Legacy-Kassette).
4. Strukturierte Ausgabe:
   - `response_format` nur, wenn das Modell es unterstützt;
   - sonst Schema im Prompt plus toleranter JSON-Extraktor;
   - ein Reparatur-Retry mit Fehlerfeedback.
5. `budget.py`: Grenzen pro Zug und pro Provider, Hintergrund-Lane.
6. Jinja2-Umgebung mit den ersten Basis-Templates (Basiskontext, Intent, Erzählung, Änderungsextraktion). Weitere Prompts folgen in B5 bis B7.
7. `GET /api/v1/ai/health`: Provider-Namen, Modell, Status `configured | misconfigured | unconfigured`. **Keine** Keys, **keine** `api_base` mit Credentials, kein externer Aufruf.

**Tests**

- Für jeden Fehlertyp (Timeout, 429 mit `Retry-After`, 5xx, Verbindungsfehler, Modell nicht gefunden, leer, ungültiges JSON, Schemafehler, Stream-Abbruch) mit gemocktem LiteLLM-Transport:
  - richtige `AIError`-Unterklasse;
  - Anzahl der Versuche;
  - keine Endlosschleife.
- Fallback auf den zweiten Provider.
- Budgetüberschreitung.
- Redaktion: Kanarien-Key erscheint weder in Logs noch in Exceptions noch in `ai/health`.
- Snapshot-Tests der Prompts.
- Konfiguration selbstgehosteter Provider wird geparst (Ollama, OpenAI-kompatibel ohne Key) – nur Konfiguration, ohne Netzwerk.
- Sprachneutralität: Schemas lehnen lokalisierte Werte ab (`"2 Stunden"`, `"1.000"`, Datumstext).

**Akzeptanzkriterien**

- 100 % der genannten Fehlerpfade sind getestet.
- Keine Netzwerkverbindung in der Suite (z. B. `pytest-socket` oder ein Monkeypatch auf `socket.connect`).

**Risiken**

- Verhalten und Versionssprünge von LiteLLM. Gegenmaßnahme: Version pinnen und einen dünnen Adapter nutzen. Nur `acompletion`, `Router` und die `supports_*`-Funktionen werden verwendet.

**DoD:** wie oben; die Architektur ist aktualisiert, falls sich LiteLLM-Details anders verhalten als geplant.

**Abweichungen (S08, dokumentiert in Architektur §7.1–§7.3):**
- Fallback läuft im Gateway (Schleife über die Provider), nicht über `Router(fallbacks=…)`: Das Nebenläufigkeitslimit gilt pro Provider, und LiteLLMs `max_parallel_requests` lehnt ab, statt zu warten. Retries mit Backoff und `Retry-After` bleiben beim Router; Cooldowns sind aus.
- `ProviderConfig` hat zusätzlich `system_prompt_append` und `prefill` (FP-119). Keyless-Einträge bekommen den Platzhalter-Key `"none"`, damit LiteLLM nie Keys aus `os.environ` liest.
- `AIError` ist ein `AppError` (Problem Details: 503 `ai_unavailable`, 429 `ai_rate_limited`, 502 `ai_invalid_output`). `AICancelled` entfällt bis zum SSE-Abbruch in B5.
- `/ai/health` liefert zusätzlich `routes` und `errors` (Feldpfade). Das Gateway ist noch nicht in die App verdrahtet (erster Nutzer: Zug-Pipeline B5); LiteLLM wird nur von `app/ai/gateway.py` importiert (Import ca. 8 s).
- Die Netzwerksperre der Suite blockiert auch DNS und protokolliert jeden Versuch; der Test scheitert beim Teardown, auch wenn eine Bibliothek den Fehler schluckt.

**Abweichungen (S09):**
- `complete_structured` ist eine gemeinsame Funktion (`run_structured`) über `complete_text`; beide Gateways nutzen sie. Das Schema steht immer im System-Prompt, `response_format` kommt zusätzlich, wenn LiteLLM es bestätigt. Validierung strikt (`strict=True`), damit `"1.000"` oder `"120"` nicht als Zahl durchgehen (TI-15).
- Die Fähigkeitsprüfung (`supports_response_schema`, unterstützte Optionen) läuft einmal pro Provider beim ersten Aufruf in einem Thread: Für Ollama fragt LiteLLM dabei den Modellserver unter seiner Standardadresse.
- Budget: Jeder Aufruf belegt einen Platz, auch Reparatur-Retries. Hintergrund (`purpose == "background"`) läuft nur, wenn eingeschaltet und kein Vordergrundaufruf aktiv ist; sonst `AIBudgetExceeded` (429 `budget_exceeded`), den der Aufrufer für optionale Schritte abfängt.
- Prompts: `system.j2`, `base_context.j2` und `tasks/{intent,narration,extract_changes}.j2`. Den Szenenkontext (`game_state`) baut erst die Zug-Pipeline (B5) aus `GameState`; bis dahin ist er ein vorgerenderter Text. Das Änderungsschema für `extract_changes` folgt mit `ProposedChange` in S11.
- Erstes KI-Schema `app/ai/schemas/intent.py` (aus `plausibility-check.njk`), damit Intent-Prompt und Sprachneutralitätstests einen echten Gegenstand haben; Erweiterung in S14.
- Kein Recorder für Smoke-Läufe (FP-117 nennt ihn optional).

---

## B4 – Externer KI-Smoke-Test (freigabepflichtig)

| Feld | Inhalt |
|---|---|
| **Ziel** | Mit echten Aufrufen nachweisen, dass die KI-Funktionen funktionieren, und die Fähigkeiten des Testmodells dokumentieren. |
| **Umfang** | `tests/smoke/` mit Marker `external_ai`; `docs/ai-provider-notes.md`. |
| **Voraussetzungen** | B3. **Ausdrückliche Freigabe durch den Nutzer**, weil externe und möglicherweise kostenpflichtige Aufrufe stattfinden. Ein gültiger `api_key` im Provider-Eintrag von `AI_PROVIDERS` in der lokalen `.env`. |
| **Abhängigkeiten** | Verfügbarkeit von OpenRouter und des Modells. |

**Schritte**

1. Smoke 1: Textantwort.
2. Smoke 2: strukturierte Antwort gegen ein kleines Schema, mit und ohne `response_format`.
3. Smoke 3: Streaming.
4. Kontext-Test mit wachsendem Prompt (8k, 16k, 32k Token, Abbruch beim ersten Fehler).
5. Mehrsprachigkeit: ein Zug mit Kampagnensprache `de`. Prüfung, dass die Erzählung deutsch ist und die strukturierten Felder trotzdem kanonisch bleiben (Minuten als Zahl, englische Enums).
6. Ergebnisse dokumentieren: Latenz, JSON-Treue in 10 Versuchen, beobachtete Rate-Limits. Höchstens etwa 35 Aufrufe insgesamt.
7. Optional, falls der Nutzer einen selbstgehosteten Server bereitstellt: dieselben Smoke-Tests gegen diesen Provider.

**Tests:** Die Smoke-Tests selbst. Sie laufen nur mit `RUN_EXTERNAL_AI_TESTS=1`, sonst `skip` mit Begründung.

**Akzeptanzkriterien**

- Smoke 1 bis 3 sind grün, oder die Fehlschläge sind mit Ursache dokumentiert.
- Die Notizen enthalten keine Secrets.

**Risiken**

- Das kostenlose Modell ist nicht verfügbar oder stark limitiert. Gegenmaßnahme: Ein Ersatzmodell nur nach Rücksprache.
- Geringe JSON-Treue. Gegenmaßnahme: Prompt- oder Schema-Vereinfachung in B5 einplanen.

**DoD:** Die Notizen sind abgelegt. Die Annahme A-04 ist in der Architektur auf „bestätigt“ oder „widerlegt“ aktualisiert.

**Status:** abgeschlossen in S10 (2026-10-12). Smoke 1–3, Kontext und Zug mit `de` grün; Notizen in [ai-provider-notes.md](../ai-provider-notes.md); A-04 bestätigt.

**Abweichungen (S10):**

- **Testmodell gewechselt** (Entscheidung des Nutzers, gemäß Risiko „Ersatzmodell nur nach Rücksprache“): `openrouter/google/gemma-4-31b-it:free` war durchgehend upstream rate-limitiert (429). Neues Testmodell `nvidia_nim/z-ai/glm-5.3-flash` über `integrate.api.nvidia.com`; `moonshotai/kimi-k3` steht als zweiter Eintrag in `AI_PROVIDERS` (nur angetestet, 363 s Latenz).
- `max_tokens` in den Smoke-Tests 2 000–4 000, weil das Reasoning-Modell bei kleinem Limit leer antwortet.
- Umgang mit `response_format`: die Smoke-Tests überschreiben die Fähigkeitsprüfung des Gateways testweise, um beide Pfade zu messen.
- Übertrag nach B5: Usage im Stream (`stream_options.include_usage`), großzügige `max_tokens`, Latenz von 1,5–2,5 min pro Zug in UX und Timeouts berücksichtigen.

---

## B5 – Kernschleife (P0) und API v1

| Feld | Inhalt |
|---|---|
| **Ziel** | Vollständig spielbarer Kern über die API mit Fake-KI, zusätzlich verifiziert mit echter KI. |
| **Umfang** | FP-001, FP-002, FP-012 (P0-Änderungstypen), FP-013 (abgelöst), FP-027, FP-030, FP-047, FP-060, FP-061, FP-062, FP-063, FP-064, FP-069, FP-076, FP-080, FP-090 (Basis), FP-100, FP-101, TI-03, TI-07, TI-15, NF-06, NF-12 (Kampagnensprache), NF-13. |
| **Module** | `application/turn_service.py`, `campaign_service.py`, `generation_service.py`; `ai/proposals.py`, `ai/schemas/*`; `api/v1/{campaigns,turns,world,characters,quests,world_profiles}` |
| **Voraussetzungen** | B2 und B3; B4 ist empfohlen. |
| **Abhängigkeiten** | Portierte Prompts: base-context, player-action, events-xml (als JSON), region-, location-, npc- und thing-Generatoren, game-intro, quest-generate. |

**Schritte**

1. Command-Katalog für P0-Änderungen:
   - Item erscheint, aufnehmen, ablegen, übertragen, verbrauchen;
   - Gesundheit; Status; Bedürfnis;
   - Währung; XP;
   - NPC erscheint oder geht;
   - Ort bzw. Ausgang neu;
   - Zeit; Quest erhalten bzw. Ziel erfüllt.
2. `ProposedChange`-Schemas und Validierung (Architektur §7.4) einschließlich Grenzwerten in `CampaignRules`.
3. `TurnService`:
   - Lock;
   - Deuten, Probe, Erzählen, Extrahieren, Validieren, Anwenden auf eine Kopie, Commit;
   - Idempotenz per `client_turn_id`;
   - Zugprotokoll.
4. SSE-Endpunkt (Architektur §9.3).
5. Generierungsdienst für Setting, Startregion, Orte, NPCs, Items und Stubs. Expansion genau einmal; bei KI-Fehler bleibt der Stub erhalten.
6. Neues Spiel: Charakter validieren, Kampagnensprache festlegen, Start generieren, Intro.
6a. Mitgelieferte Startinhalte (NF-13): 2–3 Weltprofile und Vorlagen, abgeleitet aus Legacy-`defs/` und `new-game-settings/`. Die deterministische Demo-Kampagne wird mit dem Fake-Provider erzeugt.
7. Bewegung über Ausgänge.
8. API v1 für P0. OpenAPI-Beschreibungen vollständig.

**Tests**

- Integrationstests mit `FakeGateway` für einen kompletten Spielfluss: neues Spiel, 3 Züge (davon einer mit Probe und einer abgelehnt), Bewegung zu einem Stub, Speichern, Neuladen, Weiterspielen.
- Für jede Ablehnungsregel ein Test, dass der Zustand unverändert bleibt.
- Doppeltes `POST` mit gleicher `client_turn_id` erzeugt nur einen Zug.
- Abbruch des Streams → Zug ist `failed`, Zustand unverändert.
- Nachbau der Legacy-Szenarien REG-1 bis REG-6 (Bewegung und Regionen) und ALT-8/9 (Ablehnung, unmögliche Aktion), soweit P0.
- Mit Freigabe: ein kompletter Zug gegen OpenRouter (Smoke).

**Akzeptanzkriterien**

- Alle P0-Features des Umfangs haben grüne Tests mit FP-ID und den Status `MIGRATED`.
- Ein Spielfluss ist per `curl` gemäß README reproduzierbar.
- ≤ 3 KI-Aufrufe pro normalem Zug, gemessen im Zugprotokoll.

**Risiken**

- Prompt-Qualität beim Wechsel von XML auf JSON. Gegenmaßnahme: Die Prompt-Texte bleiben inhaltlich nah am Legacy-Stand, verglichen wird mit einem Smoke-Lauf.
- Lange Generierungszeit einer Region. Gegenmaßnahme: Fortschritt per SSE (TI-14).

**DoD:** wie oben; die README enthält den Abschnitt „Spielen über die API“.

**Status:** abgeschlossen in S11–S14 (2026-10-12), Restarbeiten am 2026-10-13 (siehe Bericht `docs/reports/2026-10-13-B5-kernschleife-api.md`). Smoke-Test gegen den echten Provider mit Freigabe: `tests/smoke/test_external_play.py`, grün am 2026-10-13 (Lauf 4; sehr langsam mit dem Testmodell, Bericht §6).

**Abweichungen (S11–S14), begründet:**

- **Ein Aufruf pro Stub-Expansion** (`LocationDetails`: Beschreibung, NPCs, Dinge, neue Ausgänge) statt der Legacy-Kette aus Orts-, NPC- und Ding-Generatoren. Grund: Latenz von 22–78 s pro Aufruf (B4). Ein Regionseingang braucht zwei Aufrufe (Region, dann Eingang).
- **Neues Spiel = `POST /campaigns`**, ohne separates `/new-game` und ohne Status `draft`: Die Kampagne wird erst gespeichert, wenn Generierung und Intro erfolgreich waren. Ein Abbruch hinterlässt nichts. Wiederholung = neue Kampagne, alte Daten bleiben.
- **Bewegung nur über `POST …/move`** mit `exit_id`. Wie in Legacy (REG-3) bewegt ein Zug niemanden: Die Deutung erkennt ein Reiseziel und Begleiter (`Intent.travel`), der Zug liefert sie als `travel` (`exit_id`, `companion_ids`), der Client bestätigt mit `/move`. Begleiter reisen mit, ohne der Party beizutreten. Ein entdeckter Weg entsteht als `new_exit` (Stub + Ausgang); REG-4 ist so nachgebaut.
- **Zeit pro Zug nur aus der Deutung** (`Intent.minutes`, begrenzt durch `CampaignRules.max_minutes_per_turn`). Die Extraktion meldet keine Zeit, so gibt es eine einzige Quelle.
- **Abgelehnter Zug (ALT-8):** Eingabe und Begründung (`plausibility`) landen im Verlauf, sonst ändert sich nichts. Das entspricht dem Legacy-Szenario. Ein Eintrag `player-action` entsteht nicht.
- **`npc_appear` im Zug** legt einen schlichten NPC an (Name, Beschreibung, Level des Orts) ohne eigenen Generator-Aufruf, damit es bei 3 Aufrufen bleibt. Übertrag B6 (g, Hintergrundjobs): Nachgenerierung.
- **`CampaignRules` werden nicht gespeichert** (Standardwerte für alle Kampagnen), bis FP-105 sie editierbar macht. So bleibt das Spielstandformat unverändert.
- **Tod und Kampfunfähigkeit** kommen als Vorschlag `condition` (wie Legacy `deathIncapacitation`), nicht automatisch bei Gesundheit 0. Leichen zählen pro ausgeführtem Zug herunter und verlassen nach 5 Zügen die Szene (der Datensatz bleibt, damit Verweise gültig bleiben). Den Tod des **Spielers** lehnt der Vorschlag ab; Spielende und Kampf folgen in B6 (b).
- **XP für besiegte Gegner** (`defeated_enemy`): `max(25, 50 × Gegnerlevel)`, einmal nach Spielerlevel skaliert, ohne Deckel (die Regel rechnet, nicht die KI); Legacy teilte zweimal (BUG-03). Erfolgs-XP im selben Zug entfallen wie in Legacy.
- **Item-Wirkung** (`item_used`, Legacy `itemIngest`/`itemInflict`) wendet `effects_on_target` an; erneutes Benutzen frischt den Effekt auf. Verbrauch meldet die KI getrennt (`consume`).
- **Neue Skills** nur über den Vorschlag `new_skill` (FP-032, BUG-06); niemand erhält sie automatisch.
- **NPC-Ausrüstung:** Generierte NPCs bringen bis zu 4 Dinge mit; Ausrüstbares wird deterministisch in den ersten freien Slot gelegt (kein `player-equipbest`-Aufruf). Spieler: `POST …/player/equip|unequip`.
- **Modifikatoren** aus ausgerüsteten Dingen, ihren Modulen, Implantaten und Ortseffekten gehen in Proben, maximale Gesundheit, Heilung und Zeit-Ticks ein (`app/domain/modifiers.py`).
- **Tagesabschnitte** (dawn/day/dusk/night) mit den Legacy-Grenzen als Konstanten; Datum, Feiertag und Lichttext als Indizes bzw. Kalenderdaten (`app/domain/world/clock.py`). Konfigurierbar mit dem Kalender in B6 (d).
- **`<N>` nur mit Spielleiterfreigabe** (Übertrag aus S02) gehört zu FP-005 und damit zu B7 (S43); bis dahin wertet das Backend keine Inline-Würfelsteuerung aus.
- **LiteLLM lädt keine `.env` mehr:** Im DEV-Modus rief LiteLLM beim Import `load_dotenv()` auf und kopierte so die nächste `.env` aus einem Elternverzeichnis samt Keys in `os.environ`. `LITELLM_MODE=PRODUCTION` verhindert das (Test `test_importing_the_gateway_does_not_load_a_dotenv_file`).
- **Token- und Zeitgrenzen für Reasoning-Modelle:** `AI_MAX_TOKENS` (Standard 16 000) und `AI_GENERATION_TIMEOUT_SECONDS` (Standard 600). Der Smoke-Test zeigte: Eine Startregion braucht 8 105 Ausgabe-Tokens (6 139 Reasoning) und 227 s; mit 4 000 Tokens kam die Antwort leer zurück. Usage kommt jetzt auch im Stream (`stream_options.include_usage`).
- **Smoke-Fixes:** Nur der Router wiederholt (`max_retries: 0` und `allowed_openai_params`; bei `nvidia_nim` waren es 9 statt 3 Anfragen). Generierungsaufrufe werden gestreamt und am Ende ganz validiert (`TextRequest.stream`), weil der Endpunkt nicht gestreamte Anfragen nach ~5 min beendet.
- **Inhaltsregeln über den Reparatur-Retry:** `StructuredRequest.check` meldet verbotene oder doppelte Namen und unbekannte Verweise im Plan wie Schemafehler (FP-089). Legacy brauchte dafür eigene Neubenennungs-Prompts.
- **Seltenheit per Seed-RNG** statt KI-Wahl (FP-080). NPC-Attribute kommen als Stufe (`terrible` … `legendary`) und werden wie in Legacy mit ±1 gewürfelt.
- **Lock pro Kampagne antwortet 409**, statt zu warten. Ein laufender Zug blockiert Bewegung, Snapshots und weitere Züge derselben Kampagne.
- **SSE:** Ein Verbindungsabbruch des Clients bricht den Zug nicht ab; der Endstand bleibt per GET abrufbar. `AICancelled` entsteht nur beim Abbruch der Aufgabe (z. B. Shutdown). Ereignisse fertiger Züge bleiben für späte Clients im Speicher (die letzten 100). Ein beim Neustart noch `running` gespeicherter Zug liest sich als `failed`/`interrupted`.
- **Gateway wird erst beim ersten KI-Bedarf gebaut:** LiteLLM öffnet für `ollama/…` schon im Router-Konstruktor eine Verbindung; die Netzwerksperre der Suite hat das erkannt.
- **Startinhalte:** `legacy/new-game-settings/` ist per `legacy/.gitignore` nicht im Repository (F-03). Übernommen wurde nur die Struktur (Charaktervorlage), keine Inhalte (möglicherweise Nutzerdaten). Zwei Profile statt drei.
- **Demo-Kampagne** als Builder `tests/demo.py` (`uv run python -m tests.demo <data_dir>`) über die echte API mit FakeGateway, nicht als eingecheckte Datei.
- **OpenAPI** liegt als `backend/openapi.json` mit Drift-Test vor; die TS-Typen folgen mit `frontend/` (F0), TI-07 bleibt bis dahin PLANNED.
- **Sperrlisten** gibt es nur für Englisch (aus Legacy). In anderen Sprachen ist die Sperrliste aus, Dedupe bleibt an.

---

## B6 – Spielsysteme P1

| Feld | Inhalt |
|---|---|
| **Ziel** | Funktionsparität für die großen Systeme. |
| **Umfang** | FP-006, FP-007, FP-009, FP-014, FP-015, FP-016, FP-018, FP-020, FP-021, FP-022, FP-023, FP-025, FP-026, FP-034, FP-040, FP-041, FP-044, FP-045, FP-046, FP-048, FP-053, FP-054, FP-065, FP-066 (Karten-Endpunkte), FP-067, FP-070, FP-071, FP-072, FP-079, FP-081, FP-082, FP-083, FP-084, FP-089, FP-090 (vollständig), FP-091, FP-092, FP-095, FP-096, FP-097, FP-104, FP-180, FP-181, FP-182, NF-14, TI-14, EX-03 (Daten), NF-12 (Sprachlisten). |
| **Module** | `domain/*` (fachlich), `application/{crafting_service,barter_service,background_jobs}.py`, weitere Router |
| **Voraussetzungen** | B5. |
| **Abhängigkeiten** | Prompts für Kampf, Crafting, Handel, Zusammenfassungen, Quest-Check, Housekeeping, Erinnerungen, Zufallsereignisse, Slop-Remover. |

**Schritte** (in Teilpaketen, jedes mit eigenem Testlauf)

1. **(a)** Präfixe und Zug-Sperren; Aktionsvorschläge.
2. **(b)** Kampf und NPC-Züge (BUG-14).
3. **(c)** Party, Dispositionen, Beziehungen, Fraktionen und Ansehen.
4. **(d)** Zeit, Kalender, Wetter, geplante Ereignisse und Zufallsereignisse (BUG-09).
5. **(e)** Behälter, Stapel, Crafting, Handel (BUG-12).
6. **(f)** Quests vollständig (BUG-13), Quest-Checks, Housekeeping, Tracker.
7. **(g)** Kontextkompression, Erinnerungen, Slop-Reduktion, verbotene Tropen; Hintergrundjobs mit Budget.
8. **(h)** Fähigkeitsauswahl.
9. **(i)** Schnellreise mit Serverprüfung (BUG-08); Favoriten.
10. **(j)** Item-Module, Implantate, Zauber (FP-180 bis FP-182), gebaut nach `legacy/docs/mods/modules.md`, `docs/classes/ActorAttachmentSystem.md` und `modding/ActorActivatableSystem.js`. Die Mechanik läuft über die normale Command- und Proposal-Validierung, ohne Hook-Registry.
11. **(k)** Sprachlisten pro Sprache (`defs/lang/en` aus dem Altprojekt, `defs/lang/de` neu erstellt): Slopwords, N-Gramme, verbotene Namen und Tropen (NF-12).
12. **(l)** Lebendige Welt (NF-14), siehe [sessions.md](sessions.md) S40/S41:
    - Tagesabläufe als Daten am NPC (Ort je Tagesabschnitt), deterministische Bewegung über Ausgänge mit Reisezeit; ein Welt-Tick beim Zeitfortschritt.
    - Ziele und Agenden; Offscreen-Aktionen wichtiger NPCs als `ProposedChange` mit Budget, dieselbe Validierung wie beim Spieler.
    - Ersetzt und erweitert FP-029.

**Tests**

- Pro Teilpaket Unit- und Integrationstests.
- Nachbau der Legacy-Szenarien COMBAT-*, FAST-*, TIME-*, NEED-*, PROG-*, EVENT-*, REL-*, soweit sie Features dieses Umfangs betreffen. Abweichungen werden begründet.
- Module: alle Validierungs- und Ein-/Ausbauregeln aus `modules.md` als Tabellentests. Implantate: Slot, Duplikat, Inventar-Sync. Zauber: Kostenformel, Manaprüfung, kein Wirken bei zu wenig Mana.

**Akzeptanzkriterien**

- Jedes Feature des Umfangs ist `MIGRATED` oder mit akzeptierter Einschränkung dokumentiert.
- Hintergrundjobs überschreiten das Budget nie (Test).

**Risiken**

- Umfang. Gegenmaßnahme: Teilpakete einzeln abschließen. Kein Paket beginnen, solange Tests des vorherigen rot sind.

**DoD:** wie oben.

**Status:** abgeschlossen 2026-10-14 (S22, S23, S25, S27, S29, S30, S32, S34, S35, S36, S38, S40, S41). Überträge siehe [progress.md](../progress.md), Abschluss B6.

**Abweichungen (B6), begründet:**

- **S22 – Wetter wird beim Zeitfortschritt gewürfelt, nicht beim Lesen.** Legacy rief `resolveCurrentWeather` beim Aufbau von Antworten und Prompts auf und veränderte dabei den Zustand (`Math.random`). Hier würfelt `AdvanceTime` (und `AddRegion` für das erste Wetter) mit dem Kampagnen-RNG; Lesen ändert nichts. Wechselt das Wetter mehrmals innerhalb eines langen Zeitsprungs, wird wie in Legacy nur einmal am Ende neu gewürfelt.
- **S22 – Region ohne eigenes Wetter erbt.** „Eigenes Wetter“ heißt `dynamic` und mindestens ein Wettertyp; ein generiertes `weather: null` bedeutet „Wetter der umgebenden Region“. Die Legacy-Heuristik über Ortsnamen („… interior“/„… exterior“) wird nicht portiert (kein Parsen von Namen in der Kampagnensprache, F-04); ohne Angabe gilt ein Ort als `exposed` wie in Legacy.
- **S22 – Tagesabschnitte gehören zum Kalender** (`Calendar.segments`, Standard = Legacy-Grenzen) statt zur globalen Konfiguration. Das Feld ist additiv mit Standardwert; alte Spielstände laden unverändert, deshalb kein `schema_version`-Sprung.
- **S22 – Kalender-Endpunkte:** `GET /world-profiles/calendar/default`, `POST /world-profiles/calendar/generate` (KI, speichert nichts; die Validatoren des `Calendar` steuern den Reparatur-Retry) und `GET /campaigns/{id}/calendar`. Den Kalender einer laufenden Kampagne zu ersetzen (Legacy `PUT /api/calendar`) folgt mit den Spielleiterwerkzeugen (B7): Datumsangaben und Wetter-Jahreszeiten hängen daran. Die nur für Bilder genutzten Jahreszeiten-Texte (`vegetationDescription`, `interiorDescription`) werden erst mit den Bildern (FP-130) übernommen.
- **S22 – Szenarien:** TIME-1 auf die Zeitmechanik reduziert (Erholung beim Schlafen kommt als KI-Vorschlag `heal`), TIME-2 seit B5, TIME-3 vollständig. TIME-4 und TIME-7 gehören zu den geplanten Ereignissen (S23), TIME-5 zu den Fahrzeugen (B7, S44), TIME-6 zu „Während du weg warst“ (S38/S42).
- **S23 – Ereignisse ohne Tool-Schleife.** Legacy ließ das Modell bei fälligen Ereignissen Welt-Tools aufrufen (TinyBrain-Plan, dann deterministische Ausführung). Hier liefert ein strukturierter Aufruf `happened`, Zusammenfassung, Prosa und dieselben `ProposedChange`s wie ein Zug; `apply_changes(…, at=<Ereignisort>)` prüft sie am Ort des Ereignisses. Neue Vorschläge: `schedule_event` (in Minuten oder `{day_index, minute}`, höchstens `max_schedule_minutes` voraus) und `description` (Ding oder Ort ändert sich sichtbar).
- **S23 – Alles oder nichts pro Ereignis (EVENT-7):** Wird eine Änderung abgelehnt, bleibt das Ereignis offen und nichts ändert sich. Neu: Nach `max_event_failures` (3) Fehlversuchen gilt es als übersprungen, damit ein kaputtes Ereignis nicht jeden Zug einen Aufruf kostet (Feld `failures`, additiv).
- **S23 – EVENT-5 angepasst:** Ein Ereignis, das während einer Aktion fällig wird, wird direkt nach der Aktion im selben Zug als eigener sichtbarer Eintrag erzählt, statt die Aktionsprosa neu zu schreiben (Legacy `scheduled-event-interruption-rewrite`, ein zusätzlicher Aufruf). Reihenfolge im Verlauf: Aktion, Ereignis-Protokoll, Ereignis-Prosa.
- **S23 – Budget:** Ereignisse laufen nach der Aktion im selben Zug und mit dessen Budget (`AI_MAX_CALLS_PER_TURN`); höchstens `max_event_resolutions` (3) pro Zeitfortschritt. Ist das Budget erschöpft oder fällt der Anbieter aus, bleibt das Ereignis offen (`postponed`) und der Zug gelingt trotzdem. Bei `/move` werden fällige Ereignisse nach der Ankunft aufgelöst, ohne Zugbudget, begrenzt durch `max_event_resolutions`.
- **S23 – Zufallsereignis in einem Aufruf:** Prosa und Änderungen kommen zusammen (`RandomEvent`), Legacy brauchte Erzählung plus Event-Check. Wahrscheinlichkeiten in `CampaignRules.random_events` (Legacy-Standardwerte; Party aus wie in Legacy). Orts- und Regions-Seeds liefert die Generierung gleich mit (`random_events` in `RegionPlan` und `LocationDetails`), statt eines eigenen Prompts `generate-random-events`. Die Datei-Seeds liegen als `app/domain/defs/random_events.yaml` vor (englische Anweisungen an das Modell, nicht für den Spieler).
- **S23 – Verlaufsarten:** `scheduled-event` (Protokoll, für die UI verborgen), `scheduled-event-prose` (sichtbar, nur wenn der Spieler anwesend war), `random-event` (sichtbar). SSE-Phase `events` neu. Endpunkt `GET …/scheduled-events`.
- **S25 – Angriffe aus der Deutung statt Tool-Aufrufen.** Legacy ließ das Modell `resolveAttack`/`resolveAreaAttack` aufrufen. Hier nennt `Intent.attacks` Angreifer, Ziele (IDs), Waffe, Skill, Schadensattribut, Wirksamkeit und beim Flächenangriff die Position; `app/domain/combat.py` würfelt mit dem Kampagnen-RNG, wendet den Schaden sofort an und startet den Kampf. Erzählung und Extraktion bekommen die Ergebnisse (`attacks.j2`), die Extraktion meldet den Schaden nicht noch einmal. Ungültige Angriffe (doppeltes Ziel, mehrere Ziele ohne Fläche, Ziel nicht da, Waffe nicht dabei) fallen mit Hinweis weg; zu große Umstandsmodifikatoren werden wie bei Proben verworfen (BUG-05).
- **S25 – NPC-Züge mit zwei Aufrufen:** Plan (wer handelt wie, Angriffe nur benannt) und danach Prosa mit Änderungen (`NarratedChanges`). Legacy brauchte eine Liste plus pro NPC Aktion, Angriffscheck und Prosa. Wer im Spielerzug schon angegriffen hat, handelt nicht noch einmal (COMBAT-1/2). Freundliche und feindliche Grenzen getrennt (BUG-14). Ohne Kampf gelten `npc_turns` (aus, wie Legacy), im Kampf `combat_npc_turns` (an, je 2). Die Häufigkeit würfelt der Kampagnen-RNG. Bei Budget- oder KI-Fehler entfallen die NPC-Züge, der Zug gilt.
- **S25 – Kampfstatus pro Kampagne** (`GameState.in_combat`, additiv) statt pro Akteur: Jeder Angriff startet ihn, der Vorschlag `combat` setzt ihn, und er endet am Zugende, wenn am Ort kein feindlicher NPC mehr kämpfen kann. Feindlich heißt vorerst `is_hostile`; Dispositionen folgen in S27.
- **S25 – Tod des Spielers:** Der Vorschlag `condition` darf den Spieler töten. Danach lehnt `POST …/turns` mit 422 `player_dead` ab (wie `/move` schon vorher); weiter geht es über einen Snapshot. Legacy kannte kein Spielende.
- **S25 – Szenarien:** COMBAT-1 bis COMBAT-3 nachgebaut, angepasst an den Zugablauf (Angriffe aus der Deutung). Die Legacy-Abwehrskills Evade/Deflect gibt es in der Skill-Liste nicht; Standard ist `Dodge` mit halbem Level als Bonus.
- **S27 – Dispositionen nur in `typical_step`:** Der Vorschlag `disposition` nennt Achse und Richtung, die Regel rechnet einen Schritt (4), beim ersten Eindruck dreifach (Legacy-Konfiguration), begrenzt auf −200..200. Feindselig ist, wer das Flag eines Gegners trägt oder auf einer Achse die Feindschwelle erreicht (nur `platonic` hat eine, −31); Kampf, NPC-Züge, Party und Prompt nutzen dieselbe Funktion. `hostile_to_friendly` wie Legacy.
- **S27 – Fraktionsruf nur mit Zeugen** (Spieler, Party oder Anwesende der Fraktion), Schritte 1 und 4 wie Legacy. Neue Fraktionen und die Startwerte des Spielers kommen im selben Aufruf wie die Startregion (`NewGamePlan.factions`, `faction_standings`), statt eigener Prompts; geprüft per Reparatur-Retry. Neue Fraktionen nur, wenn das Weltprofil mehr (`default_faction_count`) verlangt als es mitbringt. Fraktionen löschen geht nur ohne Verweise (sonst 422 über die Invarianten).
- **S27 – Erinnerungen in einem Aufruf** für alle Zurückbleibenden beim Verlassen eines Orts (Legacy: ein Aufruf pro NPC) und für die Party alle 12 Züge im Zug (mit dessen Budget). Gespeichert werden höchstens 30 pro NPC, der Prompt zeigt die neuesten 10; die KI-Auswahl wichtiger Erinnerungen (`choose_important_memories`) entfällt. Ziele aktualisiert die Lebendige Welt (S41). Hintergrund-Erinnerungen bei der Regionsgenerierung (`npc_memory_gen`, Backstory) entfallen; die NPC-Beschreibung trägt das.
- **S27 – Aliase in der Generierung** (`aliases`, 0–3 pro NPC) statt eines eigenen Prompts `npc-generate-aliases`. Mehrdeutige Namen werden nicht geraten: Begleiter und Gegner einer vergleichenden Probe werden dann mit Hinweis übergangen.
- **S27 – Szenarien:** REL-1 bis REL-6 und REL-8 nachgebaut (REL-7 gibt es nicht). FAST-4 betrifft die Schnellreise und folgt in S38; die Alias-Auflösung selbst prüfen REG-3 und `test_aliases_resolve_and_ambiguity_is_not_guessed`.
- **S29 – Crafting mit zwei Aufrufen** in allen vier Modi: Plausibilität und Probe (Schritt 1), dann das Ergebnis für den gewürfelten Grad samt Prosa (Schritt 2). Legacy holte erst ein Standard-Ergebnis und schrieb es dann für den Grad um (bis zu drei Aufrufe plus Prosa). Inputs, Verbrauch (nur ausgewählte Inputs, je einmal), Seltenheit und Slots prüft die Domäne, Fehler gehen in den Reparatur-Retry. Die Stufe neuer Dinge ist die höchste der Inputs bzw. des Ziels, sonst die des Orts. Triviale Versuche gelingen immer (Legacy). Gecraftete Szenerie bleibt am Ort, Items gehen ins Inventar. Salvage verbraucht das Ziel, Harvest merkt sich Zeitpunkt und Ertrag.
- **S29 – Erreichbar** ist, was der Spieler trägt, was am Ort liegt, und was in Behältern davon steckt. Ein Bewegungsweg (`POST …/things/{id}/move`) ersetzt `give`, `drop`, `container/move-in|move-out` und Aufnehmen; geschlossene Behälter nehmen nichts auf. „Separate“ (KI zerlegt ein Ding) ist der Modus `salvage`. `teleport` von Dingen ist Spielleiterwerkzeug (B7).
- **S29 – Behälter öffnen:** Bei Verschluss bewertet ein Aufruf den beschriebenen Versuch (Probe wie eine Aktion), die Regeln würfeln; danach entstehen ausstehende Inhalte genau einmal, mit exakten Namen und Mengen der Seeds (Legacy-Multiset-Prüfung als Reparatur-Retry).
- **S30 – Handel:** Sitzungen liegen im Spielstand (`GameState.barter_sessions`, additiv; BUG-12) und laufen nach 60 Spielminuten ab. Ein Preisaufruf pro Sitzungsbeginn und pro Feilschen; der Feilsch-Wurf (W20 + bester Handelsskill gegen dasselbe, ±10 = „major“) würfelt der Kampagnen-RNG statt `Math.random`. Die Abrechnung ist reine Regel: nur angebotene Dinge, Mengen geprüft, Währung nie unter 0, ein zahlungsschwacher Händler nur mit `accept_shortfall`. Einmal pro Spieltag fällt ein zufälliges Drittel bis zwei Drittel des Handelsbestands weg (deterministisch per RNG), neuer Bestand und Händlergeld kommen im selben Preisaufruf (Legacy: eigene Generatoraufrufe pro 8 Items). Der Abschluss-NPC-Zug nach dem Handel (`runBarterConclusionNpcTurn`) entfällt; der Verlauf erhält einen Eintrag `trade`.
- **S32 – Module, Implantate, Zauber als normale Commands** (`InstallModule`, `RemoveModule`, `InstallImplant`, `RemoveImplant`, `SpendNeed`, `LearnSpell`) und Vorschläge (`module_installed`, `module_removed`, `implant_installed`, `implant_removed`, `spell_learned`), ohne Hook-Registry. Ein Basis-Item mit Modulen nimmt sie beim Übergeben und Verkaufen mit (Legacy ließ die Verknüpfung beim Inventarwechsel fallen); aufteilen, verbrauchen oder verarbeiten erst nach dem Ausbau. Ziel-Effekte von Waffe und eingesetzten Modulen wirken bei einem Treffer mit Schaden. Implantate: Kapazität pro Slot konfigurierbar (Standard 1, Legacy unbegrenzt); ein gestapeltes Implantat muss erst geteilt werden.
- **S32 – Zauber wirken im Zug:** Die Deutung nennt `spell`; die Regel prüft und zieht die Kosten (Bedürfnis `mana`) vor der Erzählung ab. Reicht das Mana nicht, scheitert die Aktion (`implausible_failure`), ohne Probe und ohne Angriffe. Die Wirkung beschreiben Erzählung und Extraktion wie bei jeder Aktion.
- **S34 – Quest-Angebote statt sofortiger Quests:** `quest_received` legt ein Angebot an (`GameState.quest_offers`, additiv; Legacy hielt offene Bestätigungen ebenfalls im Spielstand). Belohnungen stehen im Angebot (Währung ≤ `max_currency_change`, XP ≤ `max_quest_xp`, Items als Namen, Ruf, Dispositionen nach der Legacy-Intensitätsformel) und werden beim Erfüllen des letzten Pflichtziels in derselben Transaktion vergeben; `ClaimQuestReward` verweigert ein zweites Mal. Belohnungs-Items entstehen schlicht aus ihrem Namen (Legacy generierte sie per KI). Die Benefits-Registry hatte nur Mod-Handler (EX-01).
- **S34 – Quest-Check und Housekeeping** laufen am Zugende alle 5 bzw. 4 Züge mit je einem Aufruf aus dem Zugbudget; ihre Ergebnisse sind gewöhnliche Vorschläge (`objective_completed`, `quest_received`, `tracker`, `relationship`). Housekeeping-Quests sind Angebote mit Inhalt (Legacy: eigener `quest-generate`-Aufruf pro Zusammenfassung). Tracker speichern typisierte Werte, Countdowns ihren Fälligkeitszeitpunkt; höchstens 15.
- **S35 – Präfixe:** `#` legt nur einen Verlaufseintrag an (kein Aufruf, immer erlaubt); `?` ist ein Aufruf mit Antwort, Spielstand bis auf den Verlauf unverändert (keine Zeit, Ereignisse, NPC-Züge); `!` überspringt Deutung und Probe (0 Minuten), Erzählung und Extraktion laufen wie immer durch die Validierung, aber nur mit `CampaignRules.game_master_mode` (bis B7 nicht über die API schaltbar, sonst 422 `game_master_mode_required`).
- **S35 – Fähigkeiten:** Startfähigkeiten (3 je Level bis zum Startlevel) kommen im Plan des neuen Spiels, sonst wäre jedes neue Spiel sofort gesperrt (Legacy: eigener Zuteilungsaufruf). Optionen erzeugt `POST …/ability-selection/options` (ein Aufruf, gespeichert bis zur Wahl); das Lesen (`GET`) ändert nichts (Legacy generierte beim Lesen). Alle nicht gewählten Optionen gelten als abgelehnt, auch ersetzte Vorauswahlen (PROG-6). NPC-Level-ups (PROG-9: automatische Fähigkeiten und Punkte) folgen mit der Lebendigen Welt; NPCs haben nie eine offene Wahl. Der Spielleiter-Levelaufstieg (PROG-1) gehört zu B7.
- **S35 – Zug-Sperren** gelten auch für offene Quest-Angebote (Legacy blockierte den Chat bis zur Antwort).
- **S36 – Slop-Reduktion:** Erkennung als reine Funktion über die neue Prosa plus die letzten 12 Erzähleinträge (ppm wie Legacy); nur was in der neuen Prosa vorkommt, zählt. Bis zu `slop_attempts` (2, Legacy-Standard) Rewrite-Aufrufe aus dem Zugbudget; geliefert wird immer Text. Der Client hat die ursprüngliche Prosa schon gestreamt; maßgeblich ist der Endstand in `turn_completed` (Feld `narration`, dazu `slop`). Angewandt auf die Zugerzählung; Ereignis-, NPC- und Intro-Prosa folgen bei Bedarf.
- **S36 – Sprachlisten:** `app/domain/defs/lang/<code>/` (en aus Legacy, de neu verfasst: eigene Slopwords, N-Gramme, Stoppwörter, Tropen und Ortsnamen; die Liste übernutzter NPC-Namen ist sprachunabhängig und für de identisch). Legacy-Tokenisierung kannte nur a–z; hier zählen Buchstaben jeder Schrift.
- **S36 – Hintergrundjobs** (`app/application/background_jobs.py`): nach jedem abgeschlossenen Zug als eigene Aufgabe mit eigenem Lock-Durchlauf; Szenenzusammenfassungen (je 20 Einträge, sobald mehr als 12 ungefasste da sind) und fehlende Kurzbeschreibungen (je 10). Lane `background`: aus mit `AI_BACKGROUND_ENABLED=false`, verweigert während eines Vordergrundaufrufs, höchstens `background_calls` (2) pro Zug; ein beschäftigter Kampagnen-Lock lässt die Jobs aussetzen. Die Test-Fixture schaltet sie aus und testet sie gesondert. TI-14 (Fortschritt der Generierung per SSE) ist nicht Teil von S36 und bleibt offen.
- **S38 – Schnellreise auf dem Server:** Ziel muss besucht und über erkundete Orte erreichbar sein (sonst 422 vor jeder Änderung, BUG-08); die Reise dauert die Routenzeit, Party und benannte Begleiter kommen mit, Zurückbleibende erinnern sich, fällige Ereignisse werden bei Ankunft aufgelöst (gleicher Ablauf wie `/move`). Eine Reiseprosa zu einem entfernten, besuchten Ziel liefert im Zug `travel` mit `fast_travel: true` und `exit_id: null`; bestätigt wird mit `POST …/fast-travel`. Die zufälligen feindlichen Ankünfte unterwegs gehören zu FP-073 (B7), „Während du weg warst“ (FAST-5, FAST-6/TIME-6) zu S42. Der Story-Teleport (FAST-6 Kontrast) ist Spielleiterwerkzeug (B7).
- **S40 – Lebendige Welt I:** `Actor.routine` (Ort je Tagesabschnitt, je Jahreszeit überschreibbar) und `Actor.journey` (additiv). Der Tick läuft in `AdvanceTime`: NPCs mit Tagesablauf (nicht in der Party, lebend, handlungsfähig) brechen nach einem stabilen Versatz von 0–29 Minuten je NPC und Tag auf und gehen Ausgang für Ausgang (Dijkstra, auch über Stubs); ein Ausgang dauert seine Reisezeit. Der Versatz kommt aus einer Prüfsumme statt aus dem Kampagnen-RNG, damit Proben und Loot unverändert bleiben. Bei langen Zeitsprüngen zählt nur der Tagesabschnitt am Ende. Kommen und Gehen am Ort des Spielers wird als `npc-arrived`/`npc-departed` im Verlauf festgehalten. Tagesabläufe liefert die Ortsgenerierung (Ortsnamen der Region, Reparatur-Retry); Story-Bewegungen (`MoveActor`) verwerfen laufende Pläne.
- **S41 – Lebendige Welt II, ein Aufruf für alle:** Wie Legacy handeln wichtige NPCs (`Actor.important`, aus der Generierung) zweimal pro Spieltag (07:00 und 19:00), höchstens 5 (`offscreen_npcs`), die am längsten nicht dran waren. Statt Kurznotiz plus neuem Ort liefert die KI pro NPC eine Notiz, neue Ziele, ein Reiseziel und Änderungen. Die Änderungen laufen durch `apply_changes` am Ort des NPCs; zusätzlich gilt eine Positivliste von Änderungsarten, und jede Änderung, die den Spieler berührt (Gesundheit, Inventar, Effekte), wird verworfen. Ein Reiseziel wird zur Besorgung (`Journey.errand`) mit echter Reisezeit; danach übernimmt der Tagesablauf wieder. Der Job läuft im Hintergrund-Lane (abschaltbar, `background_calls`); der erste Durchlauf setzt nur die Marke. Die wöchentliche Legacy-Variante entfällt. Konsequenzen für Quests und Fraktionen entstehen nur indirekt über Gegenstände, Beziehungen und geplante Ereignisse; eigene Änderungsarten dafür offscreen sind nicht freigegeben (bewusst eng, erweiterbar über die Positivliste).
- **Review B6 (2026-10-14) – Hintergrundjobs ohne Lock während der KI-Aufrufe.** Vorher hielt der Job den Kampagnen-Lock über seine Aufrufe; der nächste Zug (und `/move`, Handel, Crafting) bekam so lange 409. Jetzt: Laden und Commit unter dem Lock, Commit nur bei unveränderter Version; ein Zugstart bricht den Job der Kampagne ab. Test: `test_the_player_is_never_locked_out_and_a_stale_job_result_is_dropped`.
- **Review B6 – Offscreen-Prompt begrenzt.** `places` enthält nur noch die Orte der Regionen der Kandidaten und die Orte einen Ausgang weiter (`offscreen_places`), nicht mehr die ganze Welt; handlungsunfähige NPCs werden nicht gefragt. Test: `test_offscreen_asks_only_able_characters_about_nearby_places`.
- **Review B6 – Kontingent wichtiger NPCs pro Region (Legacy `numImportantNPCs`, 0–4, `legacy/prompts/_includes/region-generator.njk:91`, BELEGT).** `RegionPlan.important_npcs` füllt `Region.important_npcs`; die Ortsexpansion nennt die freien Plätze im Prompt und stuft Überzählige zu gewöhnlichen NPCs zurück (protokolliert, kein Reparatur-Retry). Gezählt wird, wer sich gerade in der Region aufhält. Regionen aus früheren Spielständen haben das Kontingent 0: Dort entstehen keine neuen wichtigen NPCs, vorhandene bleiben. Legacy erzeugte die wichtigen NPCs in einem eigenen Aufruf pro Region; hier entstehen sie beim Erkunden. Test: `test_important_characters_stay_within_the_region_quota`.
- **Review B6 – Zugbudget: Spielmechanik vor Prosa-Glättung.** Die Slop-Rewrites liefen vor Extraktion und NPC-Zügen und konnten bei `AI_MAX_CALLS_PER_TURN=6` zwei Aufrufe verbrauchen; dann fiel der zweite NPC-Aufruf aus und Gegner handelten im Kampf nicht. Jetzt bekommen die Rewrites nur, was nach Extraktion (1) und NPC-Zügen (2, wenn sie aktiviert sind; Kampfregeln, sobald ein Feind anwesend ist) übrig bleibt. Erkannt und gemeldet wird Slop weiterhin. Test: `test_prose_rewrites_never_take_the_calls_the_enemies_need`.
- **Review B6 – Extraktion liest die Original-Erzählung (Abweichung von Legacy).** Legacy entfernte Slop vor den Event-Checks (`legacy/api.js:20354` vor `:20437`, BELEGT); so konnte ein Rewrite, der einen Fakt verliert, die Welt verändern, obwohl der Spieler das Original gestreamt gelesen hatte. Jetzt liest die Extraktion das Original; der Rewrite ist nur Wortlaut für Verlauf und Anzeige. Test: `test_the_world_follows_the_prose_the_player_read_not_its_rewrite`.
- **Review B6 – Verbotene Namen auch für NPCs aus der Erzählung (FP-089).** Legacy prüfte sie in `ensureNpcByName` (`legacy/server.js:7313`, BELEGT). Die Extraktion bekommt dafür eine Inhaltsprüfung mit einem Reparatur-Retry (`appear_problems`; auch schon vergebene Namen). Neu ist `StructuredRequest.soft_check`: Bleibt der Name nach der Reparatur verboten, scheitert nicht der Zug, sondern `to_commands` verwirft `npc_appear` als `banned_name`. Diese letzte Prüfung gilt für jede Quelle (NPC-Züge, Ereignisse, Offscreen). Legacy benannte per eigenem Aufruf um; hier entsteht der NPC dann nicht. Der gestreamte Text kann den alten Namen einmal enthalten (wie in Legacy).
- **Review B6 – Windows.** Die Suite lief nativ unter Windows nicht (Socket-Paar der Event-Loop vom Netzwerkblocker abgefangen, Textdateien ohne `encoding`, tiktoken-Download in LiteLLM, Symlink-Recht). Behoben; dazu ein Produktfehler: `fsync_dir` öffnete Verzeichnisse, was unter Windows scheitert, und verhinderte jedes Speichern außerhalb von Docker. Unter Windows entfällt der Verzeichnis-fsync (NTFS protokolliert das Umbenennen selbst).

---

## B7 – Spielsysteme P2 und Spielleiterwerkzeuge

| Feld | Inhalt |
|---|---|
| **Ziel** | Restliche paritätsrelevante Systeme. |
| **Umfang** | FP-005, FP-008, FP-010, FP-017, FP-019, FP-024, FP-028, FP-029, FP-049, FP-050, FP-052, FP-068, FP-073, FP-074, FP-075, FP-086, FP-093, FP-094, FP-105, FP-130, FP-131, FP-133, FP-160, FP-161, FP-162, FP-166, FP-167. |
| **Module** | `api/v1/{admin,images,story}`, `application/*` |
| **Voraussetzungen** | B6. Entscheidung E-03 (Bild-Provider). |
| **Abhängigkeiten** | Für FP-130: ein Bild-Provider in `AI_ROUTES.image`. Ohne Provider ist das Feature deaktiviert, nicht kaputt. |

**Schritte**

1. Spielleitermodus (`CampaignRules.game_master_mode`) als Voraussetzung aller Mutations-Werkzeuge.
2. Admin-Commands über dieselbe Command-Validierung.
3. Bildjobs: Warteschlange, Upload-Validierung, Speicherung im Volume.
4. Lorebooks: Import, Matching mit Wortgrenzen, Budget.
5. Fahrzeuge, Gefahr und feindliche Ankünfte (BUG-10).
6. Story-Tools-Endpunkte.

**Tests**

- Ohne Spielleitermodus liefern alle Admin-Endpunkte 403.
- Upload: zu groß, falscher MIME-Typ, Polyglot-Datei werden abgewiesen.
- Lorebook-Matching und Budget.
- Szenarien HIDE-*, TIME-5 (Fahrzeuge), EVENT-* (geplante Ereignisse) als Nachbau.

**Akzeptanzkriterien:** wie B6.

**Risiken**

- Kosten der Bildgenerierung. Gegenmaßnahme: ausschließlich auf ausdrückliche Anforderung, nie automatisch im Hintergrund.

**DoD:** wie oben.

**Abweichungen (B7), begründet:**

- **S43 – Regeln pro Kampagne schon in S43** (FP-105 ist S45 zugeordnet): `GameState.rules` (additiv, `None` = App-Standard, daher kein `schema_version`-Sprung), `GET/PUT …/rules`. Der Spielleitermodus und `/rp` brauchen den Schalter pro Kampagne. `PUT …/rules` selbst braucht keinen Spielleitermodus: Es ist der Schalter, und die Anwendung ist lokal für einen Nutzer (Architektur §12). Alle Dienste lesen die Regeln über `CampaignService.rules_of(state)`.
- **S43 – 403 statt 422 für Spielleiter-Werkzeuge:** neuer Fehlercode `game_master_mode_required` (403). Das betrifft auch das Präfix `!` (bisher 422 mit demselben Text im `detail`).
- **S43 – Admin-Werkzeuge über IDs statt Namen:** Ein Endpunkt `POST …/admin/commands` mit typisierten Werkzeugen; Namensauflösung und Eingabesyntax der Slash-Befehle übernimmt der Client (FP-160, F7). `/time` geht nur vorwärts (Zeit ist monoton; Legacy erlaubte Rückwärts mit Warnung). `/awardxp` vergibt wie Legacy rohe XP ohne Deckel. `/respec_skills` setzt die Fertigkeiten auf den Grundwert zurück, ohne KI-Aufruf; die Punkte sind wieder frei (beim Spieler über `…/skills/{sid}/increase`). Legacy verteilte bei NPCs per KI neu (Übertrag). `/respec_abilities` entfernt die Fähigkeiten des Stufenbereichs, die Auswahl (FP-034) öffnet sich neu. `/set_last_seen` nimmt `minutes_ago` statt Uhrzeit-Text (§10a). Jedes Werkzeug hinterlässt einen Verlaufseintrag `admin`, der in Prompts ausgeblendet ist.
- **S43 – `/rp` als Schalter** `CampaignRules.rp_mode` statt Speichern und Wiederherstellen globaler Werte: kein Deutungsaufruf (keine Plausibilität, keine Probe, keine Zeit), keine Extraktion, keine NPC-Züge, keine Zufallsereignisse, später keine Plotprompts. Ein Zug kostet einen Aufruf.
- **S43 – `@`-Präfixe als ein strukturierter Aufruf** (`GameMasterAnswer`: Antwort plus Änderungen) statt Tool-Schleife; Änderungen laufen durch `apply_changes`. `@` und `@@` landen im Verlauf, `@@` als `gm-prompt`/`gm-answer` und ohne Sichtbarkeit in späteren Prompts und Szenenzusammenfassungen; `@@@` hinterlässt keinen Verlauf. Das Legacy-Präfix `\` (ohne Kontext und ohne Werkzeuge) ist nicht Teil von FP-010 und entfällt.
- **S43 – Eingaben während des Zugs:** `<f>` und die KI-Rückfrage (FP-019) pausieren den Zug mit `awaiting_input`; der Zug hält dabei den Kampagnen-Lock und scheitert nach 15 Minuten ohne Antwort mit `input_timeout` (ponytail-Kommentar). Abbruch (FP-017) beendet den Zug als `failed` mit Code `cancelled`. Die Rückfrage ist ein optionales Feld `question` der Deutung; danach wird einmal neu gedeutet (ein Aufruf mehr).
- **S44 – Fahrzeuge ohne eigene Fahrzeug-Regionen:** Ein Fahrzeug ist ein Ort mit `VehicleInfo`; angedockt verbindet ihn ein Ausgangspaar mit dem Halteort, unterwegs hat er keine Ausgänge (Ein- und Ausstiegssperre, keine Routen hindurch). Die Fahrt startet über die neue Änderung `vehicle_departs` (das Fahrzeug, in dem der Spieler ist, oder eines, das hier hält; Reisezeit ≤ `max_travel_minutes`), die Ankunft passiert in `AdvanceTime` genau einmal (TIME-5). Ankunft an einem Stub: nur der Hinweg, der Rückweg entsteht mit der Expansion. Legacy-Fahrzeug-Regionen, ausstehende Regionen als Ziel und die KI-Generierung von Fahrzeugen sind offen (Übertrag); Fahrzeug-Orte entstehen bis dahin über die Ortsbearbeitung (S45).
- **S44 – Feindliche Ankünfte in einem Schritt (BUG-10):** Legacy hielt Ankunftsversuche als eigenen Zustand zwischen Planung und Generierung. Hier passiert alles in der Bewegung (Lock, eine Transaktion); der Wurf nutzt den Kampagnen-RNG, deshalb gibt es keinen Zwischenzustand. Ohne KI-Antwort entfällt die Ankunft (protokolliert), die Bewegung bleibt; mehr NPCs als Platz werden verworfen statt repariert. `Region.danger_modifier` (additiv, Standard 0) wird nicht generiert (wie Legacy).
- **S44 – Versteckte NPCs:** Fehlen im Weltprofil `hiding_*`/`perception_*`, gelten dexterity/stealth und wisdom/perception (Legacy forderte die Felder per Zusatz-Prompt an). Die explizite Suche ist ein Feld `search` der Deutung und ersetzt die Probe durch je eine vergleichende Probe gegen jeden Versteckten; ein Fehlschlag nennt niemanden (`opponent_id` leer). Ein entdeckter NPC erscheint als Verlaufseintrag `npc-noticed`; fehlgeschlagene automatische Proben bleiben unsichtbar. Versteckte NPCs handeln weiterhin nicht in NPC-Zügen (wie seit S25).
- **S45 – Lorebooks pro Kampagne** statt global mit globalem Aktiv-Schalter: Sie liegen im Spielstand (`GameState.lorebooks`, additiv), damit Snapshots, Export und Kampagnenwechsel sie mitnehmen; Import als JSON-Körper statt Datei-Upload. Schlüssel treffen nur ganze Wörter (Legacy: Teilstring); Budget `lore_tokens` (2000, ≈ 4 Zeichen pro Token). Kontext wie Legacy: Aktion, Ort, Region, anwesende Figuren; die Treffer gehen in jeden Prompt der Szene (`base_context`).
- **S45 – Mysteries ohne Extra-Prompt:** Die Extraktion meldet `mystery` direkt mit privater Notiz (Legacy: `mystery_box_mention` und danach ein eigener Kontinuitäts-Prompt). Grenzen wie Legacy (3 aktive Threads, 3 offene Boxen pro Thread); ein Thread ohne offene Box endet (`concluded`). Aktive Threads stehen privat im Spielzustand, bei voller Kapazität bekommt die Erzählung den Legacy-Hinweis. Das Aufräumen läuft als Hintergrundjob alle 10 Züge. Mysteries und Plotnotizen lesen braucht den Spielleitermodus (Spoiler; Legacy zeigte sie im Story-Tools-Tab offen).
- **S45 – Plot-Hintergrundprompts als ein Aufruf** (`PlotPlan`: Zusammenfassung, mögliche nächste Entwicklungen, Tonal-Scale je Achse 1–5) alle `plot_interval` Züge im Hintergrund-Lane; Legacy hatte getrennte Prompts für Zusammenfassung, Expander, Analyse, ergänzende Story-Infos und Tonal-Scale. Unbekannte Achsen und Werte außerhalb 1–5 werden verworfen.
- **S45 – Orts- und Regionsbearbeitung** über Teil-Updates (`PUT`, nur gesendete Felder) statt eigenem `/relocate`; Mitgliedschaftskonflikte entfallen, weil ein Ort genau eine `region_id` hat. Verlässt der Eingang seine Region, verliert die alte Region ihren Eingang.
- **S46 – Bilder über das Gateway:** `AIGateway` hat zwei Mitglieder mehr (`images_enabled`, `generate_image`, Architektur §7.2). Nur der als `image` geroutete Provider malt (kein Fallback auf Textmodelle), über LiteLLM `aimage_generation`, nur base64-Antworten (eine URL würde das Backend beliebige Adressen abrufen lassen). Der Bildprompt ist ein eigener Textaufruf (`image_prompt`). Jobs liegen im Speicher (ponytail: ein Prozess, ein Neustart vergisst laufende Jobs); Status per Polling. ComfyUI bleibt bei FP-134.
- **S46 – Upload als Rohdaten** (`Content-Type: image/*`, Abfrageparameter `kind`, `id`) statt `multipart/form-data`: FastAPI bräuchte dafür `python-multipart`, eine neue Abhängigkeit. Gegen Polyglots: Typ aus den Bytes, vollständige Struktur ohne Daten nach dem Ende (PNG-Chunks mit CRC, JPEG-/GIF-Endmarker, RIFF-Größe), Suche nach Markup-Signaturen (ponytail: kein Decoder; Neukodierung bräuchte Pillow). Gespeichert unter `images/img-<zufall>.<ext>`, ausgeliefert mit `nosniff` und `Content-Security-Policy: default-src 'none'`.
- **S46 – Item in Währung (FP-086)** nur für Items, die der Spieler trägt; der ganze Stapel, Bestätigung mit der Vorschau (409 bei Änderung, wie Legacy). Legacy wandelte jedes Item per ID um.
- **S46 – NPC-Bearbeitung (FP-050)** als Teil-Update `PUT …/npcs/{aid}`; Inventar, Ausrüstung und Ort ändern sich nur über ihre eigenen Routen, Stufe und Gesundheit über die Spielleiter-Werkzeuge.

**Status:** abgeschlossen 2026-10-14 (S43, S44, S45, S46). Nicht in diesen Sessions: FP-028 und FP-029 aus dem Umfang (S41/S42), FP-160 (Client, F7). EVENT-* (geplante Ereignisse) sind seit S23 nachgebaut (`tests/integration/test_events.py`). Bericht: [B7](../reports/2026-10-14-B7-spielleitung-systeme-bilder.md).

---

## B8 – Härtung und Paritätsabnahme (Backend)

| Feld | Inhalt |
|---|---|
| **Ziel** | Nachweis, dass das Backend vollständig, sicher und dokumentiert ist. |
| **Umfang** | Sicherheitsreview SEC-01 bis SEC-06; Paritätsabgleich aller FP-Einträge; Performance-Messung pro Zug; Dokumentationsabgleich. |
| **Voraussetzungen** | B7. |

**Schritte**

1. Sicherheitsreview (optional mit Subagent, Ergebnisse werden geprüft):
   - Secrets-Scan (`gitleaks` oder `trufflehog` über das Repository);
   - Antworten auf Kanarien-Key durchsuchen;
   - Pfad-Fuzzing;
   - Upload-Tests.
2. Paritätsabgleich: Jede FP-Zeile ist `MIGRATED`, `DEFERRED` oder `EXCLUDED`, jeweils mit Test bzw. Begründung.
3. Messung: Latenz pro Zug mit Fake-KI unter 200 ms ohne KI-Zeit; Schreiben eines Spielstands mit 4 MB unter 100 ms.

**Akzeptanzkriterien**

- Keine offenen High- oder Critical-Funde.
- Paritätsdokument ohne `PLANNED` für P0 bis P2 **im Backend-Anteil** (siehe Arbeitsliste C). Zeilen, deren Rest nur noch Oberfläche ist, tragen „Backend MIGRATED, UI → Sxx“ und werden in F8/S51 abgenommen. Grund: B8 läuft (Entscheidung des Nutzers, 2026-10-14) vor dem Frontend; ohne UI ist ein Paritätsdokument ganz ohne `PLANNED` nicht erreichbar.
- Jeder Punkt der Arbeitsliste ist erledigt (mit Test) oder als `DEFERRED`/`EXCLUDED` mit Begründung eingetragen.

**DoD:** Abschlussbericht mit Zahlen.

### Arbeitsliste B8 (Stand Abschluss B7, 2026-10-14)

Gesammelt aus allen Überträgen von B4 bis B7 (`docs/progress.md`, Berichte B6 und B7). Reihenfolge: A vor C, B vor dem Abschlussbericht. Jeder Punkt folgt dem Loop-Protokoll (Test zuerst, Doku, Parität). Ein Punkt, dessen Umfang deutlich wächst (neue Abhängigkeit, Formatänderung mit Migration, Produktentscheidung), ist ein Stopp nach `prompts.md` §1.5.

**A – Backend-Lücken umsetzen (mit Test)**

| ID | Inhalt | Parität / Szenario | Quelle |
|---|---|---|---|
| B8-01 | „Während du weg warst“: einmal beim Zurückkehren nach Ablauf von `while_you_were_away_threshold_minutes` (Legacy 30), Zusammenfassung dessen, was am Ort geschah (Verlauf, NPC-Bewegungen der lebendigen Welt). S42 (Anzeige) setzt das voraus. | FP-028; FAST-5, FAST-6, TIME-6 | `legacy/api.js:29972` |
| B8-02 | Kalender einer laufenden Kampagne ersetzen (Spielleitermodus): Datum, Tagesabschnitte und Wetter-Jahreszeiten bleiben gültig, sonst 422. | FP-070 | Legacy `PUT /api/calendar`; Roadmap B6 S22 |
| B8-03 | NPC-Level-up mit automatischer NPC-Progression: `set_level` auf einen NPC erzeugt Fähigkeiten und verteilt Punkte (KI-Vorschlag, validiert), ohne offene Auswahl beim Spieler. | FP-162, FP-034; PROG-9 | `scenarios/progression/PROG-9-npc-separation.json` |
| B8-04 | `/respec_skills` für NPCs: nach dem Zurücksetzen Punkte per KI neu verteilen (Budget aus den Regeln, validiert). | FP-162 | `legacy/server.js:21998` `respecNpcSkillsForCharacter` |
| B8-05 | Dinge teleportieren (Spielleitermodus): ein Ding zu einem anderen Halter oder Ort bewegen, Mengen bleiben erhalten. | FP-081 | Legacy `/api/things/:id/teleport` |
| B8-06 | Admin-Werkzeug `advance_time` löst fällige geplante Ereignisse auf wie eine Bewegung (`WorldEvents.resolve_due`). | FP-162, FP-072 | `progress.md` S23 |
| B8-07 | Jahreszeiten-Texte des Kalenders (`vegetationDescription`, `interiorDescription`) übernehmen und in den Bildprompt für Orte geben. | FP-130 | `progress.md` S22 |
| B8-08 | Fahrzeuge aus der KI-Generierung (Ortsgenerierung kann einen Ort als Fahrzeug mit Zielen anlegen); Fahrzeug-Regionen und ausstehende Regionen als Fahrziel. Wird der Umfang zu groß: Stopp und Rückfrage, dann begründet `DEFERRED`. | FP-068 | Roadmap B7 S44 |
| B8-09 | NPCs aus `npc_appear` nachgenerieren (Hintergrundjob, Budget): vollständige Werte statt schlichter NPCs. | FP-012, FP-047 | Roadmap B5 |

**B – Entscheiden und dokumentieren** (umsetzen, wenn klein; sonst `DEFERRED` mit Begründung in Parität und README „Bekannte Einschränkungen“)

| ID | Inhalt | Quelle |
|---|---|---|
| B8-10 | TI-14: Fortschritt der Generierung (neues Spiel, Expansion) per SSE. | B6 |
| B8-11 | Token-Zählung im Stream (`stream_options.include_usage`) prüfen. | B5 |
| B8-12 | Bildjobs nur im Speicher (ponytail): akzeptieren oder persistieren. | B7 S46 |
| B8-13 | Handel: `_held()` zählt das persönliche Inventar des Händlers mit; Legacy-Verhalten klären (UNBEKANNT). | Review B6 |
| B8-14 | Lange Zeitsprünge: nur der Tagesabschnitt am Ende zählt (ponytail in `living.py`). | B6 S40 |
| B8-15 | Bestätigen und eintragen: Story-Teleport (FAST-6) ist das Admin-Werkzeug `teleport` (S43); EX-03 bleibt ausgeschlossen; Abschluss-NPC-Zug nach dem Handel entfällt. | B6, B7 |
| B8-16 | Alle `ponytail:`-Kommentare im Backend sammeln und je Kommentar prüfen, ob die Grenze für die Parität reicht. | B0–B7 |

**C – Paritätsabgleich**

- Jede FP-Zeile P0–P2: `MIGRATED` mit Testreferenz, `DEFERRED`/`EXCLUDED` mit Begründung, oder (nur wenn der Rest reine Oberfläche ist) „Backend MIGRATED, UI → Sxx“ mit Testreferenz für den Backend-Teil.
- Bekannte Kandidaten mit erledigtem Backend und `PLANNED`: FP-026, FP-042, FP-048, FP-087, FP-180, FP-181, FP-182; dazu alle UI-Zeilen (FP-140 ff.) prüfen.
- Die in A genannten Zeilen (FP-028, FP-068, FP-070, FP-081, FP-130, FP-162) wurden am 2026-10-14 bewusst auf `PLANNED` mit Rest-Verweis gesetzt.

**D – Validierung und Sicherheit**

- Secrets-Scan ohne neue Werkzeuge (`git log --all -- .env`, Key-Muster per `git grep` über History und Arbeitskopie); `gitleaks`/`trufflehog` nur nach ausdrücklicher Erlaubnis (Download).
- Volle Suite auch im Linux-Container (`docker build` + `pytest`), nicht nur unter Windows; Zahlen beider Läufe in README und Bericht.
- **Nicht in B8:** externe Smoke-Tests (`external_ai`) brauchen eine eigene Freigabe (Nutzer, 2026-10-14), ebenso jeder echte Bild-Provider-Aufruf.
- **Keine B8-Aufgabe:** die Modellwahl wegen Tempo (Entscheidung des Nutzers, `progress.md` „Offene Überträge“).

### Ergebnis der Arbeitsliste (S49, 2026-10-14)

| ID | Ergebnis | Nachweis |
|---|---|---|
| B8-01 | Erledigt. Rückkehr an einen besuchten Ort nach `CampaignRules.while_away` (30) Minuten: genau ein Verlaufseintrag `while-away` (JSON `WhileAway`: Minuten, gegangene und gekommene NPCs, Einträge dort). Story-Teleport ohne Bericht und Sichtung (FAST-6). | `test_returning_after_the_threshold_tells_once_what_happened_while_away`, `test_fast6_a_teleport_only_marks_the_visit` |
| B8-02 | Erledigt. `PUT …/calendar` (Spielleitermodus, 403), 422 bei fehlender Wetter- oder Routine-Jahreszeit, Wetter neu bestimmt. | `test_the_game_master_replaces_the_calendar_while_dates_and_weather_stay_valid` |
| B8-03 | Erledigt. NPC-Level-up per Admin-Werkzeug: Fähigkeiten für die neuen Level und Punkte per KI (`npc_progression`), geprüft, ein Reparaturversuch. | `test_prog9_an_npc_level_up_brings_abilities_and_spends_its_points` |
| B8-04 | Erledigt. NPC-`/respec_skills` verteilt den Skill-Pool neu; ohne KI-Antwort 503 und nichts ändert sich (Legacy stellt wieder her). | dito, `test_an_npc_respec_without_an_answer_changes_nothing` |
| B8-05 | Erledigt. Admin-Werkzeug `teleport_thing` (ganzer Stapel zu Ort, Figur, Handelsvorrat, Behälter; Ausgerüstetes abgelehnt). | `test_the_game_master_teleports_a_whole_stack_anywhere` |
| B8-06 | Erledigt. `advance_time` löst fällige Ereignisse wie eine Reise auf. | `test_admin_time_resolves_events_that_come_due` |
| B8-07 | Erledigt. `Season.vegetation`/`interior` (Legacy-Texte im gregorianischen Kalender, Kalendergenerator fordert sie), Ortsbild-Prompt nach Wetterlage. | `test_place_pictures_follow_the_season_outside_and_inside` |
| B8-08 | Erledigt (wie Legacy `generateRegionExitStubs`). `LocationPlan.vehicles` mit `size` „large“ (angedockter Ort) oder „huge“ (ausstehende Region innerhalb der Region, deren Eingang mit `VehicleInfo.whole_region` andockt); Ziele in der Region, in geplanten Nachbarregionen (Eingangs-Stub, Generierung beim Betreten) oder bekannten Regionen; feste Routen beginnen am Halteort. An Bord eines „huge“-Fahrzeugs aus jedem Raum (`vehicles.aboard`, Szene `aboard`, Erzählkontext); ein Orts-Fahrzeug gehört nach der Ankunft zur Zielregion. | `test_a_generated_region_brings_large_and_huge_vehicles_with_their_routes`, `test_aboard_a_huge_vehicle_anywhere_in_its_region`, `test_a_vehicle_that_arrives_in_another_region_belongs_to_it` |
| B8-09 | Erledigt. `npc_appear` erzeugt eine Skizze (`Actor.sketch`), der Hintergrundjob `flesh_out` ergänzt Klasse, Rasse, Attribute, Ziele, Geld und Besitz (fünf pro Aufruf, Budget wie alle Hintergrundjobs). | `test_npcs_from_npc_appear_get_their_full_values_in_the_background`, `test_npc_appear_makes_a_sketch` |
| B8-10 | Erledigt (TI-14). `progress_id` an `POST /campaigns` und `…/move`, `GET /progress/{id}/events` (SSE, nachgespielt und live): Schritte `region`, `location`, `intro`, `receiving` (alle 1000 Zeichen eines Streams), `done`/`failed` (`app/core/progress.py`). Keine Wiederaufnahme: ein neues Spiel ist atomar. | `test_a_new_game_and_a_move_into_unexplored_land_report_their_steps`, `test_a_failed_generation_ends_its_progress_with_failed`, `test_a_streaming_answer_reports_progress_every_thousand_characters` |
| B8-11 | Erledigt (seit B5): `stream_options.include_usage` wird gesendet, die Nutzung im letzten Chunk gelesen. Bestätigung gegen einen echten Provider braucht Freigabe. | `test_stream_requests_and_reports_usage` |
| B8-12 | Erledigt. Die Jobliste liegt in `DATA_DIR/images/jobs.json`; was beim Ende des Prozesses lief, ist danach `failed` mit `interrupted` und kann neu angefordert werden. | `test_image_jobs_survive_a_restart_and_running_ones_end_as_interrupted` |
| B8-13 | Geklärt (BELEGT `legacy/api.js:4795-4800`: Preise über `inventory` und `barterInventory`). Der Händler verkauft auch aus seinem Beutel, aber nichts Ausgerüstetes (sonst scheiterte die Übergabe). | `test_a_merchant_sells_from_its_bag_but_not_what_it_wears` |
| B8-14 | Erledigt. Lange Zeitsprünge laufen Tagesabschnitt für Tagesabschnitt; drei Tage am Stück ergeben denselben Verlauf wie Stunde für Stunde. | `test_a_long_jump_walks_through_every_part_of_the_day` |
| B8-15 | Bestätigt: Story-Teleport (FAST-6) = Admin-Werkzeug `teleport` (ohne Bericht, ohne Sichtung, Party kommt mit); EX-03 bleibt ausgeschlossen, auch die Inhalte; kein Abschluss-NPC-Zug nach dem Handel. | `test_fast6_a_teleport_only_marks_the_visit`, Parität EX-03 |
| B8-16 | 16 `ponytail:`-Kommentare geprüft, alle reichen für die Parität (Tabelle im Bericht B8 §4). | Bericht B8 |

**Abweichungen (B8), begründet:**

- **B8-01 deterministisch statt KI:** Legacy ließ die KI einen Rückkehrbericht schreiben und NPC-Bedürfnisse anpassen. Die lebendige Welt (NF-14) simuliert die NPCs bereits; der Bericht stellt nur Fakten zusammen (IDs), die Oberfläche (S42) erzählt sie, die Erzählung sieht die genannten Einträge ohnehin. Dafür werden Sichtungen wie Legacy (`recordLastSeenByPlayer`) bei jedem Besuch und beim Verlassen eines Ortes festgehalten; `last_visited` ist die Zeit, zu der der Spieler zuletzt dort war (auch für die Gefahr bei Rückkehr, FP-073).
- **B8-03 Attribut-Budget = Wachstum des Pools:** NPC-Attribute stammen aus Bewertungen, nicht aus dem Pool; ihre „freien Punkte“ sind oft negativ. Wie Legacy (`computeNpcLevelUpAttributeBudget`) zählt deshalb das Wachstum des Attribut-Pools seit dem alten Level (neuer Command `RaiseAttributes`); Skillpunkte sind die freien Punkte. Pro neuem Level genau `abilities_per_level` Fähigkeiten.
- **B8-08 „huge“-Fahrzeuge ohne eigenes Regionsfeld:** Legacy speichert `vehicleInfo` an der Region. Hier trägt der Eingang der Fahrzeugregion die `VehicleInfo` (`whole_region`); nur er dockt an, die übrigen Räume reisen mit, `vehicles.py` bleibt ein Mechanismus für beide Größen. Eine Fahrzeugregion wird vom aktuellen Halteort aus generiert. Kleine und mittlere Fahrzeuge (Pferd, Rad) ignoriert die Generierung wie Legacy.
- **B8-10 ohne Generierungsjob:** Die Anfrage bleibt synchron (wie bisher); der Fortschritt läuft über einen zweiten Kanal, den der Client vor der Anfrage öffnen kann. Kein Breaking Change.
- **Sicherheitsfund Low behoben:** Körper über 16 MiB werden vor dem Parsen mit 413 `payload_too_large` abgewiesen (`test_oversized_request_bodies_are_refused_before_parsing`); gezählt wird die angegebene Länge (ponytail-Kommentar), der Reverse-Proxy begrenzt in Phase I zusätzlich.
- **Performance:** `HistoryEntry` ist unveränderlich (frozen), Kopien des Spielstands teilen die Einträge; das JSON-Schema eines strukturierten Aufrufs wird pro Klasse einmal erzeugt. Ein Zug mit 2000 Verlaufseinträgen fiel damit von ~470 ms auf ~90 ms (ohne KI-Zeit).
- **Neu, klein:** `GET …/actors/{id}/points` (FP-033): Die Oberfläche (Charakterbogen, Statistikseite) zeigt freie Punkte, ohne Formeln selbst auszuwerten.
- **Nach dem Provider-Smoke (2026-10-15, Auftrag des Nutzers):** Das freie Testmodell scheiterte am großen Startplan (leere Antworten, falsch geschachtelt) und am Start-Ort (erfundene Orte in Tagesabläufen). Umgesetzt: (1) der Start in kleinen Antworten (`NewFactionsPlan` nur bei Bedarf, `StartRegionPlan` = `RegionPlan` mit Namen, `StartKit` mit Fähigkeiten, Gegenständen und Ansehen; Prompts `new_factions`, `start_region`, `start_kit` statt `new_game`), `test_a_new_game_asks_in_small_parts_and_repairs_only_the_broken_one`; (2) eine leere Antwort wird einmal neu gestellt, ohne die Reparatur zu verbrauchen, `test_an_empty_reply_is_asked_again_without_using_up_the_repair`; (3) Generierungspläne ignorieren Zusatzfelder, `test_harmless_extra_fields_in_a_plan_are_ignored_not_repaired`; (4) unbekannte Orte in Tagesabläufen werden verworfen statt den Ort abzulehnen, `test_generated_residents_get_routines_with_place_ids`; (5) Regionsausfahrten zu bekannten Regionen verbinden wie Legacy `connectExistingRegion`, `test_a_region_exit_to_a_known_region_connects_instead_of_repeating_it`. Ein neues Spiel kostet damit 4 Aufrufe (5 mit neuen Fraktionen) statt 3, jeder kürzer. (6) Danach scheiterte der Zug an der Zeitgrenze nicht gestreamter Aufrufe; Entscheidung des Nutzers: Streaming pro Provider (`"stream"` im Eintrag von `AI_PROVIDERS`, Pflichtfeld ohne Standardwert; der zwischenzeitliche globale Schalter `AI_STREAM` entfällt), gilt für alle Text- und Strukturaufrufe, auch beim Fallback je Provider, `test_each_provider_decides_whether_its_calls_stream`.
- Keine neue Abhängigkeit. Keine `schema_version`-Änderung: neue Felder additiv mit Standardwert (`Season.vegetation`/`interior`, `Actor.sketch`, `CampaignRules.while_away`, `VisitLocation.mode`, `IncreaseSkill.amount`, `VehicleInfo.whole_region`, `SceneView.aboard`).

---

## I – Integration und Auslieferung (gemeinsam mit dem Frontend, Auftrag Phase 6)

| Feld | Inhalt |
|---|---|
| **Ziel** | Start der gesamten Anwendung per `docker compose up`, Persistenz über Neustarts, vollständige E2E-Prüfung. Laut [Session-Plan](sessions.md) aufgeteilt: **I1 (S21)** sorgt früh für Basis-Compose, nginx, Volume und Healthchecks, sobald das Spiel im Browser spielbar ist. **I2 (S51)** ist die finale Abnahme. |
| **Umfang** | `compose.yaml`, `compose.dev.yaml`, `frontend/Dockerfile` + nginx-Konfiguration, Healthchecks, Volume, Backup- und Restore-Anleitung, E2E-Suite. |
| **Voraussetzungen** | B8 und F8. Docker ist auf dem Host verfügbar (in Phase 0 nicht geprüft, siehe README). |

**Schritte**

1. Compose-Dateien gemäß Architektur §13.
2. nginx für SSE (`proxy_buffering off`, `proxy_read_timeout`).
3. Nicht-root-Nutzer, schreibgeschütztes Dateisystem.
4. E2E mit `AI_FAKE_SCRIPT`: neues Spiel → Züge → `docker compose restart` → Kampagne ist noch da.
5. Ohne `.env`: Die UI zeigt den Status „KI nicht konfiguriert“, und es gibt keinen Absturz.
6. Prüfung, dass das Frontend-Bundle keine Secrets enthält: `grep` nach dem Kanarien-Key und nach `OPENROUTER` im `dist/`-Verzeichnis.
7. Backup und Restore einmal real durchspielen.

**Akzeptanzkriterien**

- Alle Befehle der README funktionieren wortgetreu.
- Die E2E-Suite ist grün.
- Der Smoke mit echter KI ist grün (mit Freigabe).
- Alle Abnahmekriterien aus §15 des Auftrags sind abgehakt und in der README dokumentiert.

**Risiken**

- Plattformunterschiede (macOS/Linux, ARM/x86). Gegenmaßnahme: Multi-Arch-Basisimages, Test auf dem Host.

**DoD:** README-Status „lauffähig (Docker)“ mit Datum und Testergebnissen.

### Ergebnis I1 (S21, 2026-10-20)

| Schritt / Prüfung | Ergebnis | Nachweis |
|---|---|---|
| 1. Compose-Dateien (§13) | `compose.yaml`, `compose.dev.yaml`, neu `compose.e2e.yaml`; `backend/Dockerfile` mit Zielen `build`, `e2e`, `runtime` (Standard); `frontend/Dockerfile` (Vite-Build plus `check-dist`, dann `nginx:1.29-alpine`) | `docker compose build && docker compose up -d && curl -fsS http://127.0.0.1:8080/api/v1/health && docker compose down` grün |
| 2. nginx für SSE | `proxy_buffering off`, `proxy_cache off`, `proxy_read_timeout 1h`, `client_max_body_size 16m` (Übertrag Proxy-Limit) | Live-Erzählung und Fortschritt im Browser über nginx (E2E gegen Docker); 20-MB-Körper → 413 von nginx |
| 3. Nicht-root, read-only | Backend uid 10001, nginx uid 101; `read_only` mit `tmpfs: /tmp`, `cap_drop: ALL`, `no-new-privileges`; nur `127.0.0.1:8080` veröffentlicht (Übertrag Compose-Bind), Backend ohne Port | `docker compose exec … id`; `touch /app/x` → Read-only file system, `/data` beschreibbar; `docker compose port` |
| 4. E2E mit Fake-KI gegen Docker, Neustart | 54 bestanden, 3 übersprungen (`design.spec.ts`: `/_design` nur im Dev-Build), 8,3 min; nach `docker compose restart` 47 von 47 Kampagnen da, danach ein Zug im Browser gespielt | `E2E_BASE_URL=http://127.0.0.1:8080 npm run test:e2e`; Kampagnenliste vor und nach dem Neustart |
| 5. Ohne `.env` | startet, Health `ai: "unconfigured"`, Banner „Die KI ist nicht konfiguriert“, Kampagnen ansehbar | Browser gegen den Produktions-Stack ohne `.env` |
| 6. Keine Secrets im Bundle/Image | `check-dist` im Image-Build; `docker history`/`inspect`: keine Secret-Variablen (nur der öffentliche GPG-Schlüssel des Python-Basisimages); Dateisysteme beider Images exportiert und nach den echten Keys aus `.env` sowie `sk-or-v1-…`, `nvapi-…`, Kanarien-Key durchsucht: nichts; kein `.env`, kein `tests/` im Ziel `runtime` (Übertrag Bundle ohne Secrets) | Befehle in `progress.md` S21 |
| 7. Backup und Restore real | README-Befehle wortgetreu gegen `ai_rpg_data`: Wiederherstellung (47 Kampagnen), Backup, Kampagne gelöscht (404), aus dem Backup wiederhergestellt (200) | `progress.md` S21 |

**Abweichungen:** nginx lauscht im Container auf 8080 statt 80 (Nicht-root ohne Capability); zusätzliches `compose.e2e.yaml` und Image-Ziel `e2e`, damit die E2E-Suite gegen Docker läuft, ohne dass das Produktions-Image `tests/` enthält (Architektur §13, §14); `tests` aus `backend/.dockerignore` entfernt (nur das Ziel `e2e` kopiert es); `e2e_server.py` liest `E2E_BACKEND_HOST` (Standard `127.0.0.1`); Playwright läuft mit `E2E_BASE_URL` gegen einen laufenden Stack ohne eigene Server; `design.spec.ts` (3 Tests für die Dev-Seite `/_design`) wird dann übersprungen. Das Frontend-Image prüft nicht `tsc` (ein Test importiert `backend/openapi.json` außerhalb des Build-Kontexts); Typen prüft die Validierung. Der README-Befehl „Tests im Container“ entfällt: Das Produktions-Image hat weder `tests/` noch Dev-Abhängigkeiten, die Suite braucht außerdem `legacy/`.

### Ergebnis I2 (S51, 2026-10-20)

| Akzeptanzkriterium | Ergebnis | Nachweis |
|---|---|---|
| Alle Befehle der README funktionieren wortgetreu | grün, nach zwei README-Korrekturen | Lokale Entwicklung (`uv run uvicorn …`, `npm ci && npm run dev`, Health, `/api/v1/docs`, Vite-Proxy), Demo-Kampagne, Docker-Tabelle (bauen, starten, Health, Neustart, Stoppen, E2E gegen Docker, aufräumen), Backup und Restore, API-Befehle gegen Docker mit `API=…:8080` (neu in der README), externe Smoke-Tests, Legacy-Suite in einer Kopie (`node --test`, 2284 Tests, 2227 bestanden; Abweichung zu 2026-10-11, weil `legacy/` kein Lockfile hat und `npm install` neuere Pakete zieht). README ergänzt: API über Docker, Quest-Angebot beantworten (409 `pending_choice`) |
| Die E2E-Suite ist grün | grün | Lokal 57 bestanden (2×); gegen Docker 54 bestanden, 3 übersprungen (`/_design` nur im Dev-Build), vor und nach den Backend-Änderungen; Neustart des E2E-Stacks: 47 von 47 Kampagnen |
| Der Smoke mit echter KI ist grün (mit Freigabe) | grün mit `nvidia_nim/nvidia/nemotron-3-ultra-550b-a55b` (Entscheidung des Nutzers); rot mit `z-ai/glm-5.3-flash` | Container mit `.env`-Key: neues Spiel (270 s) → 5 Züge (4 per API, Zug 5 nach Quest-Angebot in der UI) → Bewegung in einen unerkundeten Ort (UI, 89 s) → Speichern (UI) → `docker compose restart` (Zustand identisch) → Zug 6 in der UI. `pytest -m external_ai` 12/12 (B6/B7-Prompts, Übertrag erledigt). Details: [Provider-Notizen](../ai-provider-notes.md) |
| Abnahmekriterien §15 abgehakt und in der README | erledigt | Checkliste in `progress.md` (S51), README-Status „lauffähig (Docker)“ |

**Gefundene Fehler und Änderungen (S51):**

- `compose.yaml` setzt `DATA_DIR: /data` fest. Eine `.env` aus `.env.example` (`DATA_DIR=./data`) überschrieb sonst das `/data` des Images: Das Backend schrieb nach `/app/data` (read-only), Health `degraded`. S21 hatte Docker nur ohne `.env` geprüft.
- Inhaltsprüfung `thing_problems` (`app/ai/proposals.py`): Attributboni und Slots generierter Dinge (Startinventar, Dinge eines Orts, NPC-Ausrüstung) gehen jetzt in die Reparatur; vorher scheiterte das neue Spiel erst beim Anwenden (422 ohne Reparatur).
- `repair_attempts` Standard 3 statt 1 (Architektur §7.3, Legacy `retryAttempts: 3`, Entscheidung des Nutzers).

**DoD:** README-Status „lauffähig (Docker)“ mit Datum und Testergebnissen (2026-10-20).
