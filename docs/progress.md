# Fortschritt

> Übergabeprotokoll zwischen den Sitzungen. Neueste Einträge stehen **oben**. Jede Session hängt am Ende genau einen Eintrag an (Format unten).
> Reihenfolge und Inhalt der Sessions: [roadmap/sessions.md](roadmap/sessions.md).

## Aktueller Stand

| | |
|---|---|
| Letzte abgeschlossene Session | **S07** – Legacy-Testkorpus; **Phase B2 abgeschlossen** (S05–S07), 2026-10-12 |
| Nächste Session | **S08** – B3: KI-Gateway (siehe `roadmap/sessions.md`) |
| Tests | Backend: 375 bestanden, 0 übersprungen (davon 59 Legacy-Korpus); ruff, format und mypy (strict) grün; Abdeckung `app/domain` + `app/persistence` 99 %. Legacy: 2235 von 2290 grün (Referenzlauf vom 2026-10-11) |
| Offene Überträge | **B5:** `domain/commands.py` mit den ersten Commands; Lock pro Kampagne und idempotente Zug-IDs (TI-11); Autosave-Auslöser nach Zügen (FP-101); Kampagnen- und Snapshot-API (FP-100, NF-06); Zugzähler `campaign.json.last_turn` pflegen; Diagnosedaten des Zuges nach `turns/`; Wurfprotokoll (TI-04); Prüfung „Gegner ≠ Handelnder“; GM-Freigabe für `<N>`; Origin-Prüfung für SSE; Modifikatoren aus ausgerüsteten Dingen, Modulen, Implantaten und Ortseffekten in die Regelaufrufe einspeisen. **B5/B6:** Szenarien NEED-1–8 und COMBAT-1–3, Flächenangriffe, Auto-Ausrüstung der NPCs, Leichenentfernung im Zug. **B6:** FP-104 `SettingsRepository`; Quest-Bestätigungen (`pendingQuestConfirmations`) und Belohnungs-Benefits; Handelsfelder (FP-084); Party-Gedächtnis; Logik für Module, Implantate, Zauber (FP-180–182); Expansion `RegionStub` → `Region` mit gleicher ID; Zustand feindlicher Ankünfte (BUG-10). **B3/B4:** Skip-Logik für `external_ai`; pro KI-Schema ein Test gegen lokalisierte Werte (TI-15); KI-Vorschlag für neue Skills; Defeat-XP ohne Doppelskalierung. **Später:** Werkzeug zum Leeren des Papierkorbs. |

## Einträge

### 2026-10-12 – S07: Legacy-Testkorpus (B2, Teil 3 – Phase abgeschlossen)

**Erledigt**
- `backend/tests/legacy_fixtures/loader.py`: liest die Formate 1.0–1.2 nur lesend und bildet sie auf `GameState` ab. Jedes Legacy-Feld ist abgebildet oder ausdrücklich verworfen; unbekannte Felder sind Lücken und lassen den Test scheitern. Die Ausgabe geht strikt durch `GameState.model_validate_json`.
- `test_legacy_corpus.py`: 28/28 laden, Zahlen = `metadata.json`, Store-Roundtrip pro Spielstand, Hash-Vergleich der Quelldateien, Skalierung der Bedürfniswerte im 1.0-Format.
- Modell-Lücken geschlossen (`docs/data-model.md` §6): Eingangs-Stubs dürfen zu einem `RegionStub` gehören (G-01, Invariante angepasst); Diagnosefelder im Verlauf begründet verworfen (G-02); Format 1.0 → 1.1 (G-03).
- Dokumentierte Reparaturen mit Zählern: 1438 Platzhalter-Effekte, 21 ungültige Modul-Slots, 15 verwaiste Stub-Herkünfte, 1 nachregistrierter Skill, 2 nicht-numerische Item-Werte.
- Gemessen: größter `state.json` 1,4 MB, Speichern ca. 33 ms, Laden ca. 36 ms.

**Tests**
- Backend: ruff, format, mypy (strict, 55 Dateien) grün; `uv run pytest -q` → 375 bestanden, 0 übersprungen (59 davon Korpus, ca. 8 s).

**Paritätsstatus geändert:** TI-12 → MIGRATED (`tests/legacy_fixtures/test_legacy_corpus.py`). FP-102 → MIGRATED (mit S06).

**Abweichungen von der Planung:** Loader unter `tests/` statt `app/persistence/` (Roadmap B2, Architektur §5).

**Offen / Übertrag:** siehe „Offene Überträge“ oben.

**Commit-Vorschlag:** ein Commit für Phase B2: `feat(backend): B2 game state model, atomic campaign store with snapshots and migrations, legacy save corpus`

**Nächste Session:** S08

---

### 2026-10-12 – S06: Persistenz (B2, Teil 2)

**Erledigt**
- `app/persistence/json_store.py`: `atomic_write` (Temp-Datei → fsync → `os.replace` → fsync des Verzeichnisses), `safe_path`/`check_id` (nur ASCII-IDs, `is_relative_to` nach `resolve`), `move`.
- `app/persistence/repository.py`: Protokoll `CampaignRepository` und `JsonCampaignRepository` mit `list_campaigns` (nach „zuletzt gespielt“), `create`, `load`, `save` (optimistische Sperre `expected_version`), `snapshot` (Rotation in den Papierkorb), `list_snapshots`, `restore` (vorher Snapshot `pre-restore`), `delete` (in den Papierkorb). Fehler `not_found`, `conflict`, `campaign_corrupt` (500), `validation_error`.
- Strenges Lesen und Schreiben: Jeder Zustand wird vor dem Speichern strikt zurückgelesen, inklusive Invarianten.
- `app/persistence/migrations.py`: lineare Kette `MIGRATIONS[n]: n → n+1`, beim Laden Snapshot `pre-migration` und atomares Zurückschreiben.
- `tests/conftest.py`: Session-Prüfung, dass kein Test eine Datei im Repository anlegt oder ändert (Gegenprobe mit einem schreibenden Test: schlägt an).

**Tests**
- Backend: ruff, format, mypy grün; `uv run pytest -q` → 316 bestanden, 0 übersprungen.
- Abbruch-Simulation (`os.replace` bzw. `os.fsync` wirft): alter Stand intakt, keine Temp-Datei (`test_a_crash_before_replace_leaves_the_old_file_intact`).
- Pfadangriffe (`../`, absolut, Backslash, Unicode-Lookalikes, Vollbreiten-Ziffern, Zeilenumbruch, NUL, Symlink aus dem Datenverzeichnis) abgewiesen.

**Paritätsstatus geändert:** FP-100 → MIGRATED (Persistenz; API in B5). TI-02 → MIGRATED. FP-101, TI-11, NF-06: Basis, bleiben PLANNED.

**Abweichungen von der Planung** (Roadmap B2, Architektur §8): `list_campaigns` statt `list`, `create` zusätzlich; Snapshot-IDs mit Bindestrich; rotierte Snapshots in den Papierkorb; `campaign_corrupt` = 500; Lock pro Kampagne erst in B5.

**Nächste Session:** S07

---

### 2026-10-12 – S05: Weltmodell und `GameState` (B2, Teil 1)

**Erledigt**
- Eingangsprüfung: 242 Tests grün, ruff/format/mypy grün.
- Analyse aller 28 Legacy-Spielstände (Feldstruktur, Zahlen, Inkonsistenzen) als Grundlage.
- `app/domain/fields.py` (Name, Text, LongText, Language, …), `world/time.py` (`GameTime{day_index, minute}`), `world/calendar.py` (Indizes statt Namen), `world/location.py`, `world/exits.py`, `world/region.py` (inkl. `RegionStub`, Wetter, Blueprints), `world/profile.py` (Weltprofil mit Sprache und Modul-Slottypen), `world/scheduled_events.py`, `items/thing.py` (ohne Stapelmenge; Module, Implantat-Slot, Behälter), `story/{quests,factions,trackers,mysteries,history}.py`, `characters/spells.py`; `Actor` um alle persistierten Felder aus §15 A.1 erweitert (inkl. `implants`, `spells`).
- `app/domain/state.py`: `GameState` mit `invariant_violations` (Verweise, genau ein Halter pro Ding, Ausrüstung, Implantate, Module, Regionen, Ausgänge, Zyklen).
- `docs/data-model.md`: Modell, Invarianten, alle Abweichungen vom Legacy-Modell.
- Befund TI-15: Pydantic liest im laxen Modus `"1.000"` als 1. Deshalb wird gespeicherter Zustand immer strikt gelesen.

**Tests**
- Backend: ruff, format, mypy grün; `uv run pytest -q` → 279 bestanden, 0 übersprungen.

**Paritätsstatus geändert:** keiner auf MIGRATED. Datenmodell-Basis in der Migrationsspalte vermerkt für FP-060–063, FP-069, FP-070, FP-080, FP-090, FP-092, FP-180–182, TI-15.

**Abweichungen von der Planung:** `domain/commands.py` entfällt bis B5 (keine ungenutzte Abstraktion).

**Nächste Session:** S06

---

### 2026-10-11 – Nachtrag zu B1: Provider-Key direkt in `AI_PROVIDERS`

**Erledigt** (Auftrag des Nutzers: keine Extra-Variablen, keine Sonderregeln für Provider)
- `ProviderConfig`: `api_key_env` entfernt; der Key steht optional im Eintrag (`api_key`, `SecretStr`). Ein altes `api_key_env` ist jetzt ein Konfigurationsfehler (`misconfigured`).
- Log-Redaktion: `register_secret`; `create_app` registriert jeden `api_key` aus `AI_PROVIDERS` (`secret_keys`, auch bei ungültiger Liste). Damit ist der Übertrag aus S01 erledigt (Keys aus `.env` standen nicht in `os.environ`).
- `.env.example`, README, `AGENTS.md`, `backend/AGENTS.md`, Architektur §7.1/§7.7/§14, Roadmap B0/B4, `prompts.md` angepasst.
- Lokale `.env` im Hauptcheckout umgestellt (Key aus der alten Variable in den Provider-Eintrag übernommen, alte Variable entfernt; Werte wurden nicht ausgegeben). Sicherung: `.env.bak` (gitignored, Rechte 600).

**Tests**
- Backend: ruff, format, mypy grün; `uv run pytest -q` → 242 bestanden. Neuer Kanarien-Fall mit einem Key ohne `sk-`-Präfix, der nur durch die Registrierung maskiert wird; Gegenprobe: ohne Registrierung wird der Test rot.

**Nächste Session:** S05

---

### 2026-10-11 – S04: Statuseffekte, Bedürfnisse, Tod, Inventar, Ausrüstung, Kampf (B1, Teil 3 – Phase abgeschlossen)

**Erledigt**
- `characters/status_effects.py`: `StatusEffect` mit Modifikatoren, Bedürfnis-Deltas pro Minute und Restdauer; Effekte wirken automatisch auf alle effektiven Werte.
- `characters/actor.py`: Lebenszustand (`kill`, `incapacitate`, `revive`, `finalize_turn`), `add_status_effect`/`remove_status_effect`, `preserve_health_ratio`, Felder für Effekte, Bedürfnisse, Inventar, Ausrüstung, Währung.
- `characters/needs.py`: datengetriebene Leisten, Zielgruppen, Stufenänderungen, Schwellen, Ticks.
- `characters/ticks.py`: `advance_time` in Legacy-Reihenfolge.
- `characters/inventory.py`: atomares Übertragen, Teilen, Zusammenführen, Währung.
- `characters/gear.py`: 17 Slots aus YAML, `equip`/`unequip` mit typisierten Fehlern.
- `rules/combat.py`: Treffer- und Schadensformeln; `checks.py` teilt dafür `bounded_circumstance` und `roll_d20`.
- `docs/rules.md` §10–14; Bericht `docs/reports/2026-10-11-S04-effekte-beduerfnisse-inventar-kampf.md`.

**Tests**
- Backend: ruff, format, mypy (strict, 32 Dateien; zusätzlich `mypy --strict app/domain`) grün; `uv run pytest -q --cov=app/domain/rules --cov=app/domain/characters --cov-fail-under=90` → 236 bestanden, 0 übersprungen, Abdeckung 99,5 %.
- Property-Tests: Inventarmengen bleiben über 2000 Zufallsoperationen erhalten, fehlgeschlagene Operationen ändern nichts; Zeit läuft monoton (Regeneration, `advance_time`).

**Paritätsstatus geändert:** FP-037, FP-038 → MIGRATED. FP-039, FP-042, FP-043, FP-095: Basis, bleiben PLANNED. BUG-11 auf Domänenebene behoben. TI-08: BUG-01–07 erledigt.

**Abweichungen von der Planung** (dokumentiert in `roadmap/backend.md` B1 und `docs/rules.md`): Tod und Kampfunfähigkeit als Flags; Inventar als ID → Menge; Währung lehnt Überziehen ab; unbekannte Wirksamkeit ist ein Fehler.

**Offen / Übertrag:** siehe „Offene Überträge“ oben.

**Commit:** ein Commit für Phase B1 (Amend), Nachricht: `feat(domain): B1 rules core – dice, formulas, checks, actors, effects, needs, inventory, combat`

**Nächste Session:** S05

---

### 2026-10-11 – S03: Akteur, Attribute, Skills, Punktepools, Gesundheit, XP (B1, Teil 2)

**Erledigt**
- `app/domain/defs/`: alle 15 `legacy/defs/*.yaml` kopiert (Herkunftszeile im Kopf, Inhalt unverändert), Loader `defs.load()`.
- `app/domain/ids.py`: `Id`-Typ (`^[a-z0-9][a-z0-9-]{0,63}$`), `slugify`.
- `app/domain/characters/attributes.py`: Attributdefinitionen aus YAML, `Modifier` mit den vier Legacy-Quellen.
- `app/domain/characters/skills.py`: `SkillRegistry` (21 Default-Skills, Suche ohne Groß-/Kleinschreibung, keine Auto-Registrierung).
- `app/domain/characters/actor.py`: `CharacterRules`, `Actor`-Kernmodell, effektive Werte, eine Bonusformel, `check_side` (Brücke zu den Proben), Gesundheit (Maximum, Schaden/Heilung, Regeneration, Abgleich bei Maximum-Änderung, `set_level`), Punktepools und geprüfte Schreibwege.
- `app/domain/rules/progression.py`: XP mit Deckel und einfacher Skalierung, Überlauf, Level-up mit Vollheilung, Party-Verteilung, Levelmaximum.
- `docs/rules.md` §6–9; README-Entscheidung E-04a (Bonusformel, vom Nutzer bestätigt).

**Tests**
- Backend: ruff, format, mypy (strict, 26 Dateien) grün; `uv run pytest -q` → 177 bestanden, 0 übersprungen. Abdeckung `rules` + `characters` 99 %.
- Property-Test: Regeneration ist monoton, bleibt ≤ Maximum und hängt nicht von der Aufteilung der Zeit ab.

**Paritätsstatus geändert:** FP-031, FP-033, FP-035, FP-036 → MIGRATED. FP-030 und FP-032: Basis, bleiben PLANNED (Gründe in der Paritätstabelle). BUG-02, BUG-03, BUG-06, BUG-07 behoben (Regressionstests).

**Abweichungen von der Planung** (dokumentiert in `roadmap/backend.md` B1 und `docs/rules.md`): `Actor` nur mit Regelfeldern; externe Modifikatoren als Liste; `Id` in `domain/ids.py`; Party-XP mit Originalbetrag pro Empfänger.

**Offen / Übertrag:** siehe „Offene Überträge“ oben.

**Commit-Vorschlag:** ein Commit für die Phase B1 (Amend), Nachricht siehe Phasenende.

**Nächste Session:** S04

---

### 2026-10-11 – S02: Würfel, Formeln, Proben (B1, Teil 1)

**Erledigt**
- Branch auf den S01-Commit `c9df836` vorgespult (fast-forward; der Worktree stand noch auf `58dbcf5`).
- `app/domain/rules/dice.py`: `Rng` (SplitMix64, Zustand = eine Ganzzahl, JSON-serialisierbar), `roll()` für `[N]dS[kh|kl|dh|dl K][±M]`.
- `app/domain/rules/formulas.py`: Formelauswertung über `ast`-Whitelist (kein `eval`), Funktionen und Variablen wie `formula-evaluator.js`.
- `app/domain/rules/checks.py`: `CheckRules` (DC, Margins, kritische Schwellen; Validierung für Level 1–20), `resolve_check`, `resolve_opposed_check`, `classify`, `parse_difficulty`, `automatic_degree`.
- `app/domain/errors.py`: `RuleViolation(code, message)`.
- `docs/rules.md` angelegt (§1–5); Bericht `docs/reports/2026-10-11-S02-wuerfel-formeln-proben.md`.
- README, Roadmap B1 und Architektur §4 nachgezogen.
- Abhängigkeiten: `pyyaml` (laut Architektur), dev `pytest-cov` (für die Abdeckungsprüfung der Phase) und `types-pyyaml` (mypy strict).

**Tests**
- Backend: ruff, format, mypy (strict, 19 Dateien) grün; `uv run pytest -q` → 123 bestanden, 0 übersprungen. Abdeckung `app/domain/rules` 99 %.

**Paritätsstatus geändert:** FP-003, FP-004 → MIGRATED. BUG-01, BUG-04, BUG-05 behoben (Regressionstests). TI-04 Basis.

**Abweichungen von der Planung:** keine Architekturabweichung. Statt `hypothesis` werden Property-Tests mit dem eigenen Seed-RNG geschrieben (keine zusätzliche Abhängigkeit). DC wird aufgerundet (gleichwertig zur Legacy-Logik, `docs/rules.md` §4.1).

**Offen / Übertrag:** B5: Wurfprotokoll im Zug (TI-04), Prüfung „Gegner ≠ Handelnder“ bei der Akteursauflösung, GM-Freigabe für `<N>` (FP-005).

**Commit-Vorschlag:** `feat(domain): seeded RNG, safe formula evaluator, skill and opposed checks (S02)`

**Nächste Session:** S03

---

### 2026-10-11 – S01: Backend-Gerüst (B0)

**Erledigt**
- uv-Projekt `backend/` (Python 3.12.13, `pyproject.toml`, `uv.lock`, `.python-version`).
  - Laufzeit: fastapi, pydantic, pydantic-settings, uvicorn.
  - Dev: pytest, httpx, ruff, mypy.
- `app/core/settings.py`: alle Variablen aus `.env.example`. Ungültige Werte brechen den Start mit Feldnamen ab; ein kaputtes `AI_PROVIDERS` bricht ihn nicht ab.
- `app/core/errors.py`: `ErrorCode`, `AppError` und Problem-Details-Handler für 404/405, 422 (ohne Eingabe-Echo) und 500 (ohne Interna).
- `app/core/logging.py`: JSON auf stdout mit `request_id`. Die Redaktion erfasst Env-Werte (`*_KEY`, `*_TOKEN`, `*_SECRET`), `Authorization` und `sk-…`-Keys. uvicorn-Logs laufen ebenfalls als JSON.
- `app/main.py`:
  - Middleware für Request-ID (Header `X-Request-ID`) und Request-Log (nur Pfad, keine Query);
  - Origin-Prüfung für nicht-sichere Methoden (403 `origin_not_allowed`).
- `GET /api/v1/health` liefert `{status, version, data_dir_writable, ai}` (`app/application/health.py`, `app/ai/providers.py`). `/api/v1/openapi.json` und `/api/v1/docs` sind erreichbar.
- `backend/Dockerfile` (python:3.12-slim, uv 0.10.10, Nicht-root-User, `DATA_DIR=/data`) und `.dockerignore`.
- Offline-Testgerüst: Netzwerk per Fixture blockiert, Marker `feature` und `external_ai` registriert, `--strict-markers`.

**Nachweise (Akzeptanzkriterien B0 und Prompt)**
- `uv run uvicorn app.main:app` startet (Worktree ohne `.env`). `/api/v1/health` lieferte 200 mit `{"status":"ok","version":"0.1.0","data_dir_writable":true,"ai":"unconfigured"}`; `/api/v1/openapi.json` lieferte 200.
- Die echte `.env` im Hauptcheckout wird korrekt gelesen, inklusive Inline-Kommentaren (`ai: configured`). Es wurden nur nicht-geheime Felder ausgegeben.
- 404/422/500 im Problem-Details-Format: `test_404_is_problem_details`, `test_422_is_problem_details_without_input_echo`, `test_500_is_problem_details_without_internals`.
- Kanarien-Test: `test_canary_key_never_appears_in_logs_or_responses`.
- Import-Regel: `test_domain_does_not_import_io_or_frameworks`.
- Settings-Validierung: `test_settings_*`.
- Origin-Prüfung: `test_mutation_from_foreign_origin_is_rejected`.
- `docker build` erfolgreich. Im Container antwortet `/api/v1/health` mit 200, Prozess läuft als uid 10001.

**Tests**
- Backend: `uv run ruff check .` grün, `ruff format --check .` grün, `mypy app` grün (14 Dateien, strict), `uv run pytest -q` → 15 bestanden, 0 übersprungen.
- Frontend: noch nicht vorhanden (F0).

**Paritätsstatus geändert:** keiner auf `MIGRATED`. Die TI-Tabelle hat jetzt eine Spalte „Migration“. Für TI-01, TI-06 und TI-13 ist die Basis mit Testreferenzen vermerkt; sie bleiben `PLANNED`, weil sie über weitere Phasen laufen.

**Abweichungen von der Planung** (dokumentiert in `roadmap/backend.md` B0, Architektur §4 und §9.1, `backend/AGENTS.md`)
- Die Planung war in `AGENTS.md` noch als „wartet auf Freigabe“ markiert. Der Start von S01 durch den Nutzer wurde als Freigabe gewertet und dort eingetragen.
- `uvicorn` ist als Laufzeitabhängigkeit ergänzt (für den Startbefehl zwingend).
- Async-API-Tests laufen über das `anyio`-Plugin statt `pytest-asyncio`. Starlettes `TestClient` ist mit httpx veraltet.
- `mypy --strict` gilt für das ganze Paket.
- `app/ai/providers.py` (nur Konfigurationsmodell und Status) entsteht bereits in B0.
- Neue Fehlercodes: `method_not_allowed`, `origin_not_allowed`, `http_error`.

**Offen / Übertrag**
- B4: Die Log-Redaktion kennt Keys nur aus `os.environ`. pydantic-settings lädt `.env`, ohne `os.environ` zu setzen. Die Auflösung von `api_key_env` muss die Werte der Redaktion bekannt machen.
- B4: Skip-Logik für `external_ai` ohne `RUN_EXTERNAL_AI_TESTS=1`.
- B4: Eindeutige Provider-Namen prüfen.
- B5: Origin-Prüfung auch für SSE-GETs.
- I1: Compose mit Healthcheck, Port-Bind `127.0.0.1` und read-only rootfs.

**Commit-Vorschlag:** `feat(backend): B0 scaffold – settings, problem details, JSON logging with redaction, health endpoint, tests, Dockerfile`

**Nächste Session:** S02

---

### 2026-10-11 – Phase 0 und 1: Bestandsaufnahme und Planung

**Erledigt**

- Analyse des Altprojekts (jetzt `legacy/`).
- Feature-Inventar.
- Architektur, Roadmaps und Session-Plan.
- Regeln in den drei `AGENTS.md`.
- `.env.example` und eine lokale `.env` mit eingetragenem OpenRouter-Dev-Key.

**Entscheidungen**

- E-02: alle KI-Anbieter, auch selbstgehostet.
- E-04: Legacy-Regelfehler korrigieren.
- F-01: keine Altdaten; Startinhalte werden abgeleitet.
- F-02: Module, Implantate und Zauber gehören zum Kern.
- F-03: `legacy/` wird mit eingecheckt; den Commit legt der Nutzer an.
- F-04: UI auf Englisch und Deutsch (i18n), Erzählung mehrsprachig.
- NF-14: Lebendige Welt mit NPC-Simulation.

**Tests:** Legacy-Suite in einer Scratch-Kopie: 2290 Tests, 2235 grün, 55 rot. Die Ursachen stehen in `feature-parity.md` §0.3.

**Offen**

- Freigabe der Planung.
- OpenRouter-Dev-Key ist in `.env` eingetragen (gitignored). Kein weiterer Handlungsbedarf.

**Nächste Session:** S01.

---

<!-- Vorlage für neue Einträge (oben unter „Einträge“ einfügen):

### JJJJ-MM-TT – Sxx: <Titel>

**Erledigt**
- …

**Tests**
- Backend: `uv run pytest` → N bestanden, M übersprungen (Grund).
- Frontend: …

**Paritätsstatus geändert:** FP-… → MIGRATED (Test: …)

**Abweichungen von der Planung:** … (und wo dokumentiert)

**Offen / Übertrag:** …

**Commit-Vorschlag:** `…`

**Nächste Session:** Sxx
-->
