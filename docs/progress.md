# Fortschritt

> Übergabeprotokoll zwischen den Sitzungen. Neueste Einträge stehen **oben**. Jede Session hängt am Ende genau einen Eintrag an (Format unten).
> Reihenfolge und Inhalt der Sessions: [roadmap/sessions.md](roadmap/sessions.md).

## Aktueller Stand

| | |
|---|---|
| Letzte abgeschlossene Session | **S51** (2026-10-20): finale Integration und Abnahme – **Phase I abgeschlossen, Session-Plan S01–S51 vollständig**. Lauffähig (Docker), mit echter KI abgenommen (`nvidia/nemotron-3-ultra-550b-a55b`). Vorher: S21 (I1) |
| Nächste Session | keine im Plan. Nach der Parität: S52–S55 (`roadmap/sessions.md`), nur nach Entscheidung des Nutzers |
| Tests | S51: Backend 1072 bestanden, 12 übersprungen (externe Smoke-Tests ohne `RUN_EXTERNAL_AI_TESTS`); extern 12/12 mit nemotron (glm: 9/12); Frontend Vitest 278 bestanden (44 Dateien); Playwright lokal 57 bestanden, gegen Docker 54 bestanden, 3 übersprungen (`/_design` nur im Dev-Build); Docker-Validierung (§1.4) grün. Hinweis: Der Sitzungswächter `_no_writes_outside_tmp_path` meldet einen Fehler, wenn während des Laufs Dateien im Repository geändert werden (auch `backend/data` vom lokalen Dev-Server); Vitest hatte unter Last einmal 277/278 |
| Offene Überträge | **Keine Session-Überträge mehr (S51).** Nutzeraktionen: nemotron-Eintrag in `.env` an die erste Stelle von `AI_PROVIDERS` (glm schaffte am 2026-10-20 kein neues Spiel); NVIDIA-Key rotieren. Bild-Smoke später (kein Bild-Provider). Das Volume `ai_rpg_data` enthält die Smoke-Kampagne „Valley Days“. Spätere Iterationen: `docs/backlog.md`. Historie der Überträge: Einträge unten. |

## Einträge

### 2026-10-20 – S51: Finale Integration und Abnahme (I2) und Abschluss Phase I

**Erledigt**
- Eingangsprüfung vollständig grün (Backend 1070/12, Frontend 278, E2E lokal 57, Docker-Validierung).
- E2E-Suite gegen Docker (README wortgetreu), Neustart des E2E-Stacks, Aufräumen mit `down -v`.
- Smoke mit echter KI im Container (Freigabe im Startprompt): fünf Läufe, die ersten vier rot (siehe unten), der fünfte grün; dazu `pytest -m external_ai` zweimal (Übertrag B6/B7-Prompts, Freigabe des Nutzers in der Sitzung).
- Backup und Restore real mit der Kampagne aus dem Smoke.
- Alle README-Befehle ausgeführt; README ergänzt (API über Docker, Quest-Angebot beantworten).
- Drei Fehler behoben (Abschnitt „Gefundene Fehler“), TI-01, TI-05, TI-13 abgenommen.
- Doku: README (Status „lauffähig (Docker)“), `feature-parity.md`, Architektur §7.3, Roadmap I „Ergebnis I2“, `ai-provider-notes.md`, `AGENTS.md`, diese Datei.

**Gefundene Fehler**
1. **`DATA_DIR` im Container** (`compose.yaml`): Eine `.env` aus `.env.example` setzt `DATA_DIR=./data`; `env_file` überschrieb damit das `/data` des Images, das Backend zeigte auf das schreibgeschützte `/app/data` (Health `degraded`, `data_dir_writable: false`). S21 prüfte Docker nur ohne `.env`. Behoben: `environment: DATA_DIR: /data` (gewinnt gegen `env_file`); danach Health `ok`.
2. **Unbekannte Attribute an generierten Dingen** (`app/ai/proposals.py`, `app/application/generation_service.py`): nemotron gab dem Startinventar einen Bonus auf `perception`; das wurde erst beim Anwenden abgelehnt (422 `invalid_action`), ohne Reparatur, das neue Spiel scheiterte. Behoben: `thing_problems` prüft Slot und Attribute in der Inhaltsprüfung (Startinventar, Dinge eines Orts, NPC-Ausrüstung). Tests zuerst rot: `test_a_kit_bonus_for_an_unknown_attribute_goes_back_to_the_model`, `test_a_bonus_for_an_unknown_attribute_in_a_place_goes_back_to_the_model` (ersetzen `test_a_bonus_for_an_unknown_attribute_is_refused`, der den Abbruch festschrieb).
3. **Nur ein Reparaturversuch** (`app/ai/gateway.py`): Legacy erlaubt 3 (`legacy/config.default.yaml:188` `retryAttempts: 3`, `legacy/PromptRetryPolicy.js:6-16`, BELEGT). Mit 1 scheiterte das neue Spiel in 4 von 4 Läufen am letzten Versuch (u. a. 5 statt höchstens 4 Regionsausgänge). Entscheidung des Nutzers: Standard 3. Test zuerst rot: `test_after_three_repairs_a_controlled_error_is_raised`; sechs Tests, die genau zwei schlechte Antworten skripteten, auf vier umgestellt.

**Smoke mit echter KI (Docker, `.env`-Key, API über nginx und UI im Browser)**

| Lauf | Modell | Ergebnis |
|---|---|---|
| 1 | `nvidia_nim/z-ai/glm-5.3-flash` (`.env`) | neues Spiel 502 nach 34 min: zwei leere Antworten (~12 min je), dann 5 Regionsausgänge |
| 2 | glm | neues Spiel 502 nach 38 min: fehlende Felder, fehlendes `weather`, gesperrter Name |
| 3 | `nvidia_nim/nvidia/nemotron-3-ultra-550b-a55b` (Entscheidung des Nutzers; Überlagerung nur für die Sitzung, Key aus `.env` per Shell, `.env` unverändert) | 422 nach 167 s: Fehler 2 |
| 4 | nemotron, Fehler 2 behoben | 502 nach 170 s: Fahrzeughalt unbekannt, Reparatur mit 5 Regionsausgängen → Fehler 3 |
| 5 | nemotron, 3 Reparaturen | **grün** |

Lauf 5 im Einzelnen: neues Spiel „Valley Days“ (`frontier-fantasy`, `de`) 270 s, deutsches Intro; Szene mit 8 Wegen. Züge 1–4 per README-API-Befehlen (27–148 s; Wurf `success`, Mystery, zwei Gegenstände aufgehoben, Zeit). Zug 5 per API → 409 `pending_choice` (Quest-Angebot aus Zug 4, korrektes Verhalten); in der UI erscheint der Dialog „Eine Entscheidung wartet“, Quest „Moos für die Kräuterfrau“ angenommen, Zug 5 in der UI gespielt (Live-Erzählung über nginx, „Die Welt dreht sich weiter …“). Bewegung in der UI nach „Old Watermill Exterior“ (unerkundet, Generierung 89 s, NPC Henrik Möller, neuer Weg ins Innere). Speichern in der UI („Von Hand gesichert · Zug 5“). `docker compose restart`: Ort, Anwesende, Verlauf (Hash), 7 Snapshots und Quest vorher und nachher gleich. Zug 6 in der UI nach dem Neustart: `completed`, eine Änderung mit Grund abgelehnt (`npc_arrival: invalid_action`).

`pytest -m external_ai`: glm 9 bestanden, 3 rot in 1:56 h (Zeitüberschreitung, Provider-Fehler, neues Spiel 502); nemotron **12 bestanden** in 16:52 min (inkl. aller B8-Prompts: Kalender, NPC-Level-up, NPC-Details, Nachbarregion mit Fahrzeugschema). Übertrag „Provider-Smoke B6/B7“ damit erledigt.

**Abnahme-Checkliste (Auftrag §15)**

Der Text des Auftrags liegt nicht im Repository; die Gliederung folgt den Kategorien des S51-Startprompts, die Kriterien den Roadmaps (B8, F8, I) und `AGENTS.md`.

*Funktionalität*
- [x] Neues Spiel aus Weltprofil mit KI-Welt und Intro: Smoke Lauf 5; E2E `[FP-149] a complete new game through the form, listed after a reload`; `test_new_world_builds_a_consistent_region_from_one_plan`.
- [x] Züge mit Deutung, Probe, Erzählung, Änderungen: Smoke Züge 1–6; E2E Abenteuer-Specs; Backend `tests/api/test_turns.py`.
- [x] Bewegung und Ortsgenerierung: Smoke (UI); E2E `map.spec.ts`; external `test_new_game_turn_and_move_against_the_real_provider`.
- [x] Speichern, Laden, Snapshots: Smoke (UI-Speichern, Neustart); E2E Spielstände sichern und wiederherstellen.
- [x] Quests mit Angeboten: Smoke (Dialog, Annahme); `[FP-…]`-Tests aus S20/S37.
- [x] Funktionsparität: 132 FP `MIGRATED`, 12 `DEFERRED`, 4 `EXCLUDED` (jeweils mit Begründung), FP-078 → NF-05; TI 14 `MIGRATED`, 1 `DEFERRED`; keine FP- oder TI-Zeile `PLANNED` (`docs/feature-parity.md`). Plugins und Mods ausgeschlossen (EX-01).

*Backend*
- [x] Python 3.12, FastAPI, Pydantic v2, Schichten `api → application → domain` plus `ai`, `persistence`: `test_domain_does_not_import_io_or_frameworks` (TI-01).
- [x] Lint, Format, Typen: `ruff check .`, `ruff format --check .` (198 Dateien), `mypy app` (126 Dateien) grün.
- [x] Tests offline: `uv run pytest -q` → 1072 bestanden, 12 übersprungen (externe Smoke-Tests); Netz gesperrt (`_block_network`).
- [x] Performance (B8): Zug ohne KI-Zeit < 200 ms, 4-MB-Spielstand < 100 ms (in der Suite).
- [x] Backend autoritativ: Würfe, DCs, Zeit, XP im Backend; die KI schlägt vor (Smoke: abgelehnte Änderungen mit Grund).

*Frontend*
- [x] React, TS strict, Vite, Tailwind, TanStack Query: `typecheck`, `lint` (0 Warnungen) grün; Vitest 278 bestanden (44 Dateien; ein Lauf unter Last mit 1 Fehlschlag, zwei folgende Läufe 278/278, siehe Tests).
- [x] Build ohne Secrets und ohne MSW: `check-dist` im Build und im Image-Build.
- [x] i18n en/de, a11y, Responsivität: F8-Abnahme (`quality.spec.ts`: axe, Überlauf 375/768/1280 px, deutsche UI ohne fehlende Schlüssel, Tastatur) in beiden E2E-Läufen grün.
- [x] Mit echter KI im Browser: Smoke Lauf 5 (Quest-Dialog, Live-Erzählung, Bewegung, Speichern, Weiterspielen).

*KI*
- [x] Alle Aufrufe über `app/ai/gateway.py`; Fake-Provider für Tests.
- [x] KI-Ausgaben als nicht vertrauenswürdig: parsen → Schema → Fachregeln → Commands → atomar anwenden; Reparatur mit Fehlerliste (seit S51 3 Versuche wie Legacy), danach kontrollierter Fehler (`test_after_three_repairs_a_controlled_error_is_raised`); Inhaltsprüfung vor dem Anwenden (`thing_problems`).
- [x] Budget pro Zug (`AI_MAX_CALLS_PER_TURN`), Hintergrundprompts abschaltbar (TI-10).
- [x] Echter Provider: Smoke Lauf 5 und `external_ai` 12/12 (nemotron). Keine Modellfähigkeit vorausgesetzt (`litellm_supports=False`, Schema im Prompt, 15/15 im ersten Versuch).

*Persistenz & Sicherheit*
- [x] Atomare `state.json`, Snapshots, `schema_version` mit Migration (B2, Legacy-Korpus 28/28 in der Suite).
- [x] Löschen = Papierkorb: Smoke-Kampagne gelöscht (204), liegt in `trash/campaigns/valley-days-…`.
- [x] Neustart behält Daten: Produktions-Stack (Smoke) und E2E-Stack (47/47).
- [x] Backup und Restore real (README wortgetreu): Archiv 151 KB, Kampagne gelöscht (404), `stop backend`, Restore, `start` → 200, Verlauf-Hash gleich.
- [x] Secrets: nur in `.env`; Arbeitskopie (2633 Dateien) und Git-History (`git log -p --all`) ohne die zwei echten Keys (Werte nicht ausgegeben); Images ohne Keys (S21); Kanarien-Wächter suiteweit (TI-05); `/ai/health` ohne Keys.
- [x] Keine Prozessausführung, kein Code-Laden (SEC-01/06, B8); Pfad-Fuzzing (B8, in der Suite).
- [x] Netzwerk: nur `127.0.0.1:8080` veröffentlicht, Backend ohne Port; non-root, read-only, `cap_drop: ALL` (S21; Compose unverändert bis auf `DATA_DIR`).

*Ausführung & Qualität*
- [x] `docker compose up -d --build --wait` → beide `healthy`, Health `ok`, `data_dir_writable: true`, `ai: configured`.
- [x] Docker-Validierung (§1.4) grün.
- [x] E2E lokal 57 bestanden; gegen Docker 54 bestanden, 3 übersprungen.
- [x] Alle README-Befehle ausgeführt (Liste in Roadmap I „Ergebnis I2“).
- [x] Tests ohne Quelltext-Slices (TI-13): `test_tests_never_cut_out_and_run_source_text`.
- [x] Doku aktuell: README, `feature-parity.md`, Architektur, Roadmap, Provider-Notizen, diese Datei.

**Tests**
- Eingangsprüfung: Backend 1070 bestanden, 12 übersprungen; Frontend 278; E2E lokal 57; Docker-Validierung grün (zuerst mit `.env` Health `degraded` → Fehler 1).
- Neu bzw. geändert (Backend): die zwei `thing_problems`-Tests, `test_after_three_repairs_a_controlled_error_is_raised`, `test_tests_never_cut_out_and_run_source_text` (TI-13; ohne Rot-Phase, da es ein Wächter ist, Erkennung separat geprüft); angepasst auf 3 Reparaturen: `test_unusable_extraction_fails_the_turn_without_partial_changes`, `test_a_character_the_story_introduces_never_keeps_a_banned_name`, `test_names_that_stay_invalid_fail_the_generation`, `test_date_text_is_rejected_through_the_repair_path` (4), Grenze in `test_external_play.py`.
- Abschluss Backend: `ruff check .` grün, `ruff format --check .` (198 Dateien) grün, `mypy app` (126 Dateien) grün, `uv run pytest -q` → 1072 bestanden, 12 übersprungen (externe Smoke-Tests ohne `RUN_EXTERNAL_AI_TESTS`).
- Abschluss Frontend: `typecheck`, `lint` grün; `npm test -- --run` → 278 bestanden (im kombinierten Lauf einmal 277/278, Name wegen gekürzter Ausgabe nicht erfasst; zwei Wiederholungen 278/278; bekannter Zeitwackler unter Last, siehe S47/S48); `npm run build` grün inkl. `check-dist`; `npm run test:e2e` → 57 bestanden.
- E2E gegen Docker: vor den Backend-Änderungen 54 bestanden, 3 übersprungen (8,1 min); danach mit neu gebauten Images 54 bestanden, 3 übersprungen (9,0 min); `/_design` nur im Dev-Build.
- Docker (§1.4): `docker compose build && docker compose up -d && curl -fsS http://127.0.0.1:8080/api/v1/health && docker compose down` grün, Health `{"status":"ok",…,"data_dir_writable":true,"ai":"configured"}`.
- Extern: siehe Smoke.

**Paritätsstatus geändert:** TI-01 PLANNED → MIGRATED; TI-13 PLANNED → MIGRATED; TI-05 „Backend MIGRATED, UI → S51“ → MIGRATED; FP-080 und FP-115 um S51-Tests ergänzt (bleiben MIGRATED).

**Abweichungen von der Planung:** Architektur §7.3: `repair_attempts` 3 statt 1 (Entscheidung des Nutzers, Legacy-Parität). Smoke-Modell `nvidia/nemotron-3-ultra-550b-a55b` statt Testmodell glm (Entscheidung des Nutzers; `.env` unverändert). Fehlerbehebungen trotz „keine neuen Features“ (Fehler, keine Funktionen). Externe Suite zusätzlich zur Freigabe des Startprompts (Freigabe des Nutzers in der Sitzung).

**Offen / Übertrag**
- **Nutzeraktion:** in `.env` den nemotron-Eintrag (`"model":"nvidia_nim/nvidia/nemotron-3-ultra-550b-a55b"`, gleicher `api_base` und Key) an die erste Stelle von `AI_PROVIDERS` setzen; sonst startet der Stack mit glm, das heute kein neues Spiel schaffte. Weiterhin: NVIDIA-Key rotieren.
- Das Volume `ai_rpg_data` enthält jetzt die Smoke-Kampagne „Valley Days“ (und ihre Kopie im Papierkorb). Nicht gelöscht (Regel §8).
- Bild-Smoke weiterhin offen (kein Bild-Provider; Entscheidung 2026-10-20).
- Vitest-Zeitwackler unter Last (einmal 277/278): beobachten.

**Commit-Vorschlag:** `fix: I2 final acceptance – pin DATA_DIR=/data in compose (a .env from .env.example pointed the container at read-only /app/data), unknown attributes on generated things go to the repair prompt instead of failing the new game, three repair attempts like legacy; real-AI smoke in Docker green with nemotron, external smoke 12/12, backup and restore with a real campaign, acceptance checklist`

**Nächste Session:** keine im Session-Plan (S01–S51 abgeschlossen). Nach der Parität: S52–S55 (`roadmap/sessions.md`, `docs/backlog.md`), nur nach eigener Entscheidung des Nutzers.

---

### 2026-10-20 – S21: Docker-Basis (I1) und Abschluss I1

**Erledigt**
- `compose.yaml`: `backend` (Ziel `runtime`, `env_file: .env` optional und nur hier, Volume `ai_rpg_data` mit festem Namen, Healthcheck per Python-`urllib`, `extra_hosts: host.docker.internal:host-gateway`, kein veröffentlichter Port) und `frontend` (nginx, `depends_on: service_healthy`, `127.0.0.1:8080:8080`); beide non-root, `read_only` mit `tmpfs: /tmp`, `cap_drop: ALL`, `no-new-privileges`, `restart: unless-stopped`.
- `backend/Dockerfile` finalisiert: Ziele `build`, `e2e` (Dev-Gruppe, `tests/`, startet `tests/e2e_server.py`), `runtime` (Standard; nur `.venv` und `app/`, Bytecode beim Build). `frontend/Dockerfile` (Vite-Build plus `check-dist`, dann `nginx:1.29-alpine` als `nginx`), `frontend/nginx.conf` (SSE ohne Pufferung, `proxy_read_timeout 1h`, `client_max_body_size 16m`, SPA-Fallback, `/assets/` cachebar, pid und Temp-Dateien in `/tmp`). `.dockerignore` beider Kontexte schließen `.env` aus.
- `compose.dev.yaml` (Backend `--reload` auf `backend/app`, Vite-Dev-Server im Container auf 8080), `compose.e2e.yaml` (Fake-KI, eigenes Projekt `ai_rpg_e2e` und Volume `ai_rpg_e2e_data`, ohne `.env`).
- `playwright.config.ts`: `E2E_BASE_URL` lässt die Suite gegen einen laufenden Stack laufen; `design.spec.ts` dann übersprungen (`/_design` nur im Dev-Build). `e2e_server.py`: `E2E_BACKEND_HOST`.
- Doku: README (Abschnitt „Docker“ statt „Docker (geplant)“, Status, Verzeichnisstruktur, Tests), Architektur §12 (SEC-05), §13, §14, Roadmap I „Ergebnis I1“, `feature-parity.md` (TI-06), `AGENTS.md`.

**Phasenspezifische Prüfungen**
- `docker compose up -d --build --wait` → beide Container `healthy`; Health `{"status":"ok",…,"ai":"unconfigured"}` ohne `.env`.
- E2E gegen Docker (Fake-KI über nginx): 54 bestanden, 3 übersprungen (`design.spec.ts`: `/_design` nur im Dev-Build), 8,3 min.
- `docker compose restart` (E2E-Stack): 47 Kampagnen vorher und nachher; danach im Browser einen Zug in „Axe Hollow“ gespielt (Live-Erzählung, „Was sich geändert hat“).
- Ohne `.env`: Banner „Die KI ist nicht konfiguriert …“, Kampagnenliste und Kampagnen ansehbar, kein Absturz (Browser).
- Secrets: `docker history --no-trunc` und `image inspect` beider Images ohne Secret-Variablen (Treffer nur `GPG_KEY` des Python-Basisimages, ein öffentlicher Signaturschlüssel); beide Dateisysteme per `docker export` nach den zwei echten Keys aus der `.env` des Haupt-Checkouts (Werte nicht ausgegeben) sowie `sk-or-v1-…`, `nvapi-…` und dem Kanarien-Key durchsucht: sauber; kein `.env`, kein `tests/` im Ziel `runtime`; `check-dist` im Frontend-Build grün.
- Backup und Restore (README wortgetreu, gegen `ai_rpg_data`): Archiv des E2E-Volumes per Restore-Befehl eingespielt (47 Kampagnen im Produktions-Stack), Backup-Befehl → `ai_rpg_data-2026-10-20.tgz`; Kampagne `axe-hollow` gelöscht (204, danach 404), `docker compose stop backend`, Restore, `start` → 200.
- `compose.dev.yaml`: beide `healthy`, Vite-Client ausgeliefert, `/_design` 200, Backend `StatReload` aktiv; `node_modules` des Hosts unberührt (Frontend-Build danach grün).
- Weitere Stichproben: Backend nur intern (`docker compose port backend 8000` leer), `touch /app/x` → read-only, `/data` beschreibbar, `host.docker.internal` auflösbar, 20-MB-Körper → 413 von nginx, Deep-Link `/settings` → `index.html`.

**Tests**
- Eingangsprüfung: Backend grün (1069 bestanden, 12 übersprungen), Frontend grün (278), E2E 56 bestanden, 1 rot (`guidance.spec.ts:84`, axe-Zeitüberschreitung unter Last eines parallelen Docker-Builds; einzeln 4/4 grün).
- Abschluss Backend: `ruff check .` grün, `ruff format --check .` (198 Dateien) grün, `mypy app` (126 Dateien) grün, `uv run pytest -q` → 1069 bestanden, 12 übersprungen (externe Smoke-Tests ohne `RUN_EXTERNAL_AI_TESTS`).
- Abschluss Frontend: `typecheck`, `lint` grün, `npm test -- --run` → 278 bestanden (44 Dateien), `npm run build` grün inkl. `check-dist`; `npm run test:e2e` (Vite + E2E-Backend) → 57 bestanden.
- Docker (§1.4): `docker compose build && docker compose up -d && curl -fsS http://127.0.0.1:8080/api/v1/health && docker compose down` grün.

**Paritätsstatus geändert:** TI-06 „Backend MIGRATED, Compose → S21“ → MIGRATED (Compose per Befehl nachgewiesen).

**Abweichungen von der Planung** (Roadmap I „Ergebnis I1“, Architektur §13/§14): nginx im Container auf 8080 statt 80 (non-root); zusätzlich `compose.e2e.yaml` und Image-Ziel `e2e`; `tests` nicht mehr in `backend/.dockerignore` (nur das Ziel `e2e` kopiert es); das Frontend-Image prüft keine Typen (ein Test importiert `backend/openapi.json`); README-Befehl „Tests im Container“ entfällt; `compose.dev.yaml` führt `npm ci` als root aus (nur Dev).

**Offen / Übertrag**
- Logfeld `litellm_redacted` (LiteLLMs interne Markierung, `litellm/_logging.py`, gesetzt an Records u. a. von `uvicorn.error` und `httpx`): **behoben** (2026-10-20, nach Rückfrage des Nutzers): `JsonFormatter` übernimmt das Attribut nicht mehr (`app/core/logging.py`); Test `test_json_lines_carry_no_litellm_redaction_marker` (zuerst rot), Suite danach 1070 bestanden, 12 übersprungen; im neu gebauten Container 0 Zeilen mit dem Feld.
- Gerüchtesystem: **kein Paritätsthema** (geprüft 2026-10-20). `legacy/` hat keins: Gerüchte gibt es dort nur als Seed-Zeilen der Zufallsereignisse (`legacy/random_events/common.txt:39`, `:48`, BELEGT; migriert mit FP-018 in `app/domain/defs/random_events.yaml`) und als nie umgesetzte Idee (`legacy/docs/ideas/gameplay_improvement_brainstorm.md:141`, „Proposal“). Ein eigenes Gerüchtesystem wäre eine neue Funktion (NF), nicht geplant.
- Neu: `docs/backlog.md` sammelt alle Punkte für spätere Iterationen (Vereinfachungen aus `ponytail:`-Kommentaren, Gerüchtesystem BL-20, NF-Ideen, DEFERRED-Funktionen, Komfortlücken, Nutzeraktionen); verlinkt aus README, `AGENTS.md` §11 und `prompts.md` §1.3.
- Entscheidungen des Nutzers vor S51 (2026-10-20): Tempo des Testmodells bleibt vorerst, wie es ist; kein Bild-Provider vorhanden, der Bild-Smoke folgt später (nicht in S51); NVIDIA-Key rotiert der Nutzer später selbst.
- Das Volume `ai_rpg_data` stammt aus dieser Session und enthält nur die 47 E2E-Testkampagnen aus der Backup-Probe. Nicht gelöscht (Regel §8); der Nutzer kann es mit `docker volume rm ai_rpg_data` entfernen, bevor echte Spielstände entstehen. Das Test-Volume `ai_rpg_e2e_data` wurde mit `down -v` aufgeräumt (wie in der README).
- S51: echte KI im Container (`.env` mit Provider), komplette Abnahme.

**Commit-Vorschlag:** `feat: I1 Docker basis – compose with non-root read-only backend and nginx frontend (SSE without buffering, 16 MiB limit, 127.0.0.1:8080 only), healthchecks, volume ai_rpg_data, dev overlay with hot reload, e2e overlay with fake AI, Playwright against Docker, backup and restore documented and exercised`

**Nächste Session:** S51 (I2)

---

### 2026-10-19 – S50: Qualität und Paritätsabnahme Frontend (F8) und Abschluss F8

**Erledigt**
- Abnahme-Suite `frontend/e2e/quality.spec.ts`: jede Route (26 Bildschirme) in jedem Theme bei 375/768/1280 px mit axe, Überlauf und Screenshot; jede Route auf Deutsch ohne fehlenden Schlüssel; UI `de` + Kampagne `en` und umgekehrt; Tastatur-Durchlauf mit sichtbarem Fokus an jedem Halt, Zug und Bewegung ohne Maus; Messung eines Verlaufs mit 200 Einträgen. `e2e/helpers.ts`: axe wartet auf das Ende endlicher Animationen, `expect.soft` für Sweeps.
- i18n: Vitest scheitert an fehlenden Schlüsseln (`src/test/setup.ts`); 22 Pydantic-Feldfehlertypen in `en`/`de`; `de` gegen `en` auf Kopien geprüft.
- `scripts/check-dist.mjs`: MSW im Bundle bricht den Build ab.
- Performance: Bildschirme außer Kampagnenliste und Abenteuer per `lazy` (`src/app/App.tsx`, `hydrateFallbackElement`); `scripts/lighthouse.mjs` (`npm run lighthouse`, Dev-Abhängigkeit `lighthouse`). Zahlen in Roadmap F8 „Ergebnis“.
- Überträge: `awaiting_input` mit `subject` statt englischem Satz (Backend) und übersetzt; Kampagne umbenennen (Dialog, `PATCH`); Abbruch von `…/move` (Backend `unless_disconnected`, UI `useTravel`/`MoveProgress` mit `progress_id`); Wurfkarten älterer Züge (`GET …/turns?limit=`, `entry_id` an Zug und NPC-Zug; `useRecentTurns`); Verlauf gemessen, nicht virtualisiert. `isAbort` nach `api/client.ts` (dreifach gebraucht).
- Gefundene Fehler behoben: axe `label-content-name-mismatch` auf der Karte; fehlende `h1` im Weltprofil-Editor (ohne Quelle, mitgeliefert); Wurfkarten per Text verknüpft (bei wiederholter Erzählung mehrfach); Cytoscape-Schriftart; Kontrastpaar `--accent-action`/`--surface-raised` neu in `TEXT_PAIRS`; zeitabhängiger Test „neues Spiel“ (feste 50 ms).
- Doku: `feature-parity.md` (Stand, FP-005, FP-140, FP-167, TI-14, NF-06, NF-12), Roadmap F8 „Ergebnis“ und F4, Architektur §9.2/§9.3, README, `AGENTS.md`, `frontend/AGENTS.md`.

**Tests**
- Backend neu bzw. erweitert: `test_a_move_whose_client_left_is_cancelled_and_changes_nothing` (zuerst rot), `test_recent_turns_list_finished_turns_oldest_first` (zuerst rot, mit `entry_id`), `test_alt7_the_player_rolls_their_own_die` (Datenform), NPC-`entry_id` in `test_combat_turns.py`; Hilfsfunktion `post_and_leave`. `openapi.json` und `schema.d.ts` neu erzeugt.
- Frontend neu: Umbenennen (NF-06), ältere Wurfkarten und wiederholte Erzählung (FP-140, 2), Würfelanfrage in UI-Sprache (FP-005), Reise abbrechen (TI-14), `[FP-167]`, MSW in `dist/`; 13 Tests warten jetzt auf bei Bedarf geladene Bildschirme (`findBy…`). E2E neu: 7 in `quality.spec.ts`; `shell.spec.ts` und `world-profiles.spec.ts` als `test.slow()` markiert (viele axe-Läufe, liefen unter Last in 30 s aus).
- Abschluss Backend: `ruff check .` grün, `ruff format --check .` (198 Dateien) grün, `mypy app` (126 Dateien) grün, `uv run pytest -q` → 1069 bestanden, 12 übersprungen.
- Abschluss Frontend: `npm run typecheck` grün, `npm run lint` grün (0 Warnungen), `npm test -- --run` → 278 bestanden (44 Dateien), `npm run build` grün inkl. `check-dist` (keine Secrets, kein MSW), `npm run test:e2e` → 57 bestanden, `npm run lighthouse` grün (Abenteuer Desktop LCP 731 ms; Mobil 3340 ms, nur berichtet). `npm run check:api` meldet erwartungsgemäß den Diff gegen den letzten Commit (API erweitert).

**Paritätsstatus geändert:** NF-12 PLANNED → MIGRATED. FP-005, FP-140, FP-167, TI-14, NF-06 um Tests ergänzt (bleiben MIGRATED). Alle UI-Zeilen §9/§10: MIGRATED mit Frontend-Test, DEFERRED oder EXCLUDED.

**Abweichungen von der Planung:** LCP-Budget im Lighthouse-Desktop-Profil statt Mobil (Mobil 3,3 s; Entscheidung des Nutzers (2026-10-20): Das LCP-Budget gilt für das Desktop-Profil; der Mobilwert wird nur berichtet.); additive Backend-Änderungen für die Überträge (`GET …/turns`, `AwaitingInput.subject`, `entry_id`, Abbruch von `…/move`), vom Nutzer für S50 freigegeben; neue Dev-Abhängigkeit `lighthouse` (freigegeben). Dokumentiert in Roadmap F8 „Ergebnis“ und Architektur §9.2.

**Offen / Übertrag:** keine. Züge aus Logs vor S50 haben kein `entry_id` und zeigen keine Wurfkarte (kein Datenverlust, nur Anzeige).

**Commit-Vorschlag:** `feat: F8 quality and parity acceptance – axe, overflow and screenshots for every route in every theme at 375/768/1280 px, complete German UI with missing-key check, keyboard pass, Lighthouse script and route-level code splitting, no MSW in dist; carry-overs: awaiting_input as data, rename campaign, cancel a move, roll cards of older turns linked by entry id`

**Nächste Session:** S21 (I1)

---

### 2026-10-19 – S47, S48: Spielleitung, Story-Tools, Bilder (F7) und Abschluss F7

**Erledigt (S47)**
- Spielleitermodus (FP-162) deutlich gekennzeichnet: Banner auf jeder Kampagnenansicht, `GmBadge`, Navigationseintrag „Spielleitung“ nur im Modus (`useGameMaster`); ohne Modus ausgeblendet, Backend erzwingt 403.
- `features/game-master/`: alle 14 Admin-Werkzeuge als Formular, alle NPCs mit Ort, NPC-Bearbeitung (FP-050, `?npc=`, nur geänderte Felder, auch vom Bogen aus).
- Slash-Befehle (FP-160–162): `lib/slashCommands.ts`, `features/adventure/useSlashCommand.ts`, Listbox-Autovervollständigung im Eingabefeld, `CommandResult`.
- Story-Tools (FP-147): `features/story/` (Einträge, Szenenzusammenfassungen, geplante Ereignisse, Mysterien und Plotnotizen im Modus, `?tab=`).
- Lorebooks (FP-154): `features/lorebooks/`. Beziehungsgraph (FP-145): `features/relationships/` mit Liste; Backend `GET …/relationships` (`app/application/relationships.py`, additiv).
- Überträge: Debug-Details (verworfene Vorschläge) in den Einstellungen; Karte mit Kontextmenü und Umschalt-Ziehen (FP-066, `design/game/Graph.tsx` ersetzt `features/map/MapGraph.tsx`, `WayDialog` steuerbar). Story-Teleport = Werkzeug `teleport` (B8-15), Fahrzeug-Generierung seit B8-08 im Backend ohne eigene UI.

**Erledigt (S48)**
- Bilder (FP-130, FP-131, FP-133, FP-156): `design/game/Picture.tsx` (Bild oder Platzhalter), `app/PictureDialog.tsx` (`?picture=`, Lightbox, Malen mit Jobstatus, Upload mit verständlichen Fehlern), `api/queries/images.ts`, `apiRequest` sendet `Blob` roh. Bilder an Bogen, Szene (Ort, Figuren, Ausgänge), Beziehungen, Fraktionen, Item-Details. Backend `ExitView.image_id` (additiv). E2E-Fake-KI malt eine 1×1-PNG (`tests/e2e_server.py`).
- Tooltips (FP-157) für Figuren und Wege (`design/game/EntityTooltip.tsx`), Export (FP-166) in den Story-Tools, Statistik (FP-159, `features/stats/`), Ton (FP-158, `lib/sound.ts`, `design/preferences/usePreference.ts`).
- i18n: `gm.*`, `slash.*`, `story.*`, `lorebooks.*`, `relationships.*`, `stats.*`, `pictures.*`, `graph.*`, `settings.sound|debug*`, Fehlertexte `upload_too_large`, `unsupported_media`, `images_disabled`, `payload_too_large`, `interrupted` in `en` und `de`.
- Doku: `feature-parity.md` (FP-026, FP-050, FP-066, FP-130, FP-131, FP-133, FP-145, FP-147, FP-154, FP-156–FP-162, FP-166, NF-12), Roadmap F7 „Ergebnis“, Architektur §9.2, README, `AGENTS.md`, `frontend/AGENTS.md`.

**Tests**
- Backend neu: `tests/unit/characters/test_relationship_graph.py` (1, zuerst rot), `test_an_exit_picture_shows_in_the_scene` (zuerst rot). `openapi.json` und `schema.d.ts` neu erzeugt.
- Frontend neu: `lib/slashCommands.test.ts` (4), `features/story/StoryToolsPage.test.tsx` (5), `features/lorebooks/LorebooksPage.test.tsx` (3), `features/relationships/RelationshipsPage.test.tsx` (2), `features/game-master/GameMasterPage.test.tsx` (5), `features/adventure/SlashCommands.test.tsx` (4), `app/PictureDialog.test.tsx` (6), `features/stats/StatsPage.test.tsx` (3), `design/game/EntityTooltip.test.tsx` (1), Ton und Debug-Details in `AdventurePage.test.tsx` (2) und `SettingsPage.test.tsx` (1). E2E neu: `e2e/game-master.spec.ts` (3: Gating mit 403, Modus mit Befehlen und NPC-Bearbeitung, Kartenmenü und Umschalt-Ziehen), `e2e/story.spec.ts` (3), `e2e/pictures.spec.ts` (1); axe ohne serious/critical und 375/768/1280 px.
- Abschluss Backend: `uv run ruff check .` grün; `ruff format --check .` (198 Dateien) grün; `mypy app` (126 Dateien) grün; `uv run pytest -q` → 1067 bestanden, 12 übersprungen.
- Abschluss Frontend: `npm run typecheck` grün; `npm run lint` grün (0 Warnungen); `npm test -- --run` → 271 bestanden (44 Dateien, zweimal hintereinander); `npm run build` grün inkl. `check-dist`; `npm run test:e2e` → 50 bestanden. `npm run check:api` meldet erwartungsgemäß den Diff gegen den letzten Commit (API erweitert).
- Unterwegs behoben: Bildplatzhalter mit Initialen war ein axe-Fund `label-content-name-mismatch` (5 bestehende E2E-Specs rot), jetzt nur Glyphe; Statistik lief bei 375 px über (Raster ohne Spalte, „infinity“ als Riesenzahl), jetzt `grid-cols-1` und „keine Grenze“. Der Tooltip-Test wartete unter Last zu kurz (einzeln 3× grün), jetzt mit längerem Warten.

**Paritätsstatus geändert:** FP-145, FP-147, FP-154, FP-157, FP-159, FP-160, FP-162 → MIGRATED (UI); FP-130 → MIGRATED (UI); FP-156 → MIGRATED (Lightbox); FP-158 PLANNED → MIGRATED; FP-050, FP-066, FP-131, FP-133, FP-161, FP-166, FP-026 um UI-Tests ergänzt (bleiben MIGRATED). NF-12 bleibt PLANNED (Abnahme der Übersetzung in S50).

**Abweichungen von der Planung:** Roadmap F7 „Ergebnis“: zwei additive Backend-Änderungen (`GET …/relationships`, `ExitView.image_id`); Tooltips an Namen in der Szene statt im Erzähltext (Legacy-Auslösung UNBEKANNT); Platzhalter ohne Initialen (axe). Reihenfolge: F7 vor S21, wie vom Nutzer gestartet.

**Offen / Übertrag:** keine neuen. Hinweis: Der Build meldet wie schon vorher einen Chunk über 500 kB (Hauptchunk vor F7 694 kB, gzip 209 kB; jetzt 770 kB, gzip 231 kB); Bewertung in S50 (Performance). Bilder gegen einen echten Provider bleiben S51 (Freigabe).

**Commit-Vorschlag:** `feat: F7 game master and story tools – game master mode clearly marked (banner, tools, NPC editing), slash commands with completion, story tools with export, lorebooks, relationship graph with list, map context menu and shift-drag ways, pictures (placeholder, request with job status, upload with clear errors, lightbox), entity tooltips, statistics page, optional completion sound, debug details`

**Nächste Session:** S21 (I1), danach S50 (F8)

---

### 2026-10-19 – Nachtrag F6: Bedürfnisse in der Szene, Seltenheit, Ortshierarchie, Weltbearbeitung

Auftrag des Nutzers nach der Paritätsfrage: Bedürfnisleisten in der Hauptansicht, Seltenheit in Darstellung und Mechanik, Orte in Orten mit schöner Darstellung und Bearbeitung wie in Legacy.

**Erledigt**
- Backend: Attributboni nach Seltenheit und Stufe (`app/domain/items/rarity.py`: `rarity_of`, `max_attribute_bonus`, `scale_attribute_bonuses`, Rundung von null weg wie Legacy); `ThingPlan.attribute_bonuses` (Rohwerte −4…4, nur Ausrüstung) in Generierung, Crafting, Handel und Behälterinhalt; unbekannte Attribute werden abgelehnt.
- Backend: `SceneView.needs` (`need_lines` aus dem Charakterbogen) und `SceneView.region_path`; `NewExitRequest.new_place` (`kind` `location` oder `region` *innerhalb*, `new_place_commands` in `app/ai/proposals.py`); `RemoveLocation` und `DELETE …/locations/{lid}` (Spielleitermodus; abgelehnt, solange jemand dort ist oder ein Weg in eine ausstehende Region dort beginnt). `openapi.json` und `schema.d.ts` neu.
- Frontend: Token `--rarity-junk` … `--rarity-artifact` je Theme (Kontrast ≥ 4,5:1 auf `surface-raised` und `surface-sunken`, in `REQUIRED_TOKENS`/`TEXT_PAIRS`); `design/game/Rarity.tsx` (Farbe, Symbol, Text, Boni) in Inventar, Ausrüstung, Szene, Behälter, Handel; `design/game/NeedMeters.tsx` im Bogen und im Szenenpanel; Regionspfad in der Szene.
- Frontend Karte: `WayDialog` (Weg zu bekanntem Ort, neuem Ort hier oder neuer Region darin), Weg entfernen, `WorldEditors` (Ort/Region bearbeiten, Ort löschen; nur im Spielleitermodus sichtbar), Pfad und „Regionen darin“ in der Regionsansicht, verschachtelte Weltliste.
- i18n `items.rarity.*`, `items.bonuses`, `adventure.scene.needs`, `map.edit.*`, `map.refused.*` in `en` und `de`.
- Doku: `feature-parity.md` (FP-039, FP-061, FP-063, FP-074 mit Abweichung, FP-080), Roadmap F6 „Nachtrag“, `sessions.md` (S47-Übertrag präzisiert).

**Tests**
- Backend neu: `tests/unit/items/test_rarity.py` (8), in `test_generation.py` 2, in `test_campaigns.py` 2, in `test_story_api.py` 1 plus Parameter für das Gating.
- Frontend neu: Karte 7 (`MapPage.test.tsx`), Bogen 1, Szene 1; E2E `map.spec.ts` (neuer Raum betreten und erzeugt, Region darin, Bearbeiten, Löschen mit Ablehnung, axe, 375/768/1280 px) und `character.spec.ts` (Bedürfnisse, Seltenheit, axe).
- Abschluss Backend: `ruff check .` grün, `ruff format --check .` grün, `mypy app` grün, `uv run pytest -q` → 1063 bestanden, 12 übersprungen.
- Abschluss Frontend: `npm run lint` grün, `npm run typecheck` grün, Vitest 230 bestanden (34 Dateien), `npm run build` grün inkl. `check-dist`, Playwright 42 bestanden.

**Teil 2 (gleicher Tag, Auftrag des Nutzers):**
- Seltenheit: Seltenere Gegenstände behalten mehr der vorgeschlagenen Boni (`bonus_count` in `defs/rarities.yaml` aus den Legacy-Beschreibungen, gewürfelt mit dem Kampagnen-RNG; in Generierung, Crafting, Handel, Behältern).
- Quest-Zeitlimits wie Legacy über Countdown-Tracker: Tracker stehen jetzt im Erzählkontext (`prompts/trackers.j2`, vorher fehlten sie dort ganz), `SceneView.trackers` mit Restzeit, Tracker-Panel in der Szene (anlegen in Minuten/Stunden/Tagen, entfernen), Restzeit an der gleichnamigen Quest (`design/game/Deadline.tsx`, `durationText`).
- Item-Details (FP-157 für Items vorgezogen): Name überall klickbar (`design/game/ItemName.tsx`), Dialog `?item=` mit Typ, Stufe, Wert, Gewicht, Slot, Boni, Eigenschaften, Wirkungen und Verwendung; legt sich über Handel und Behälter und schließt allein.
- Test angepasst: `test_hide2_hide3_…` setzt seinen Zufallsstrom selbst (`HIDER_SEED`), weil die neuen Würfe für die Boni-Anzahl den Strom des neuen Spiels verschieben.
- Tests neu: Backend 2 (Boni-Anzahl, Tracker in Szene und Kontext); Frontend `ItemDetails.test.tsx` (3), Tracker 1, Quest-Frist 1; E2E Item-Details (375/768/1280 px) und Tracker (axe). Prompt-Snapshots `game_state`/`housekeeping` neu erzeugt.
- Abschluss: Backend 1065 bestanden, 12 übersprungen; Frontend Lint, Typen, Vitest 235, Build, Playwright 43 grün. Einmal fiel `[FP-034] an option is declined explicitly …` im vollen Vitest-Lauf aus (einzeln 3× grün, im nächsten vollen Lauf grün): Zeitwackler unter Last, beobachten.

**Offen**
- Kontextmenü und Ziehen auf dem Kartengraphen (S47); die Liste bietet dieselben Aktionen.
- Tooltips für NPCs und Orte (FP-157, S48).
- Ob echte Modelle Zimmer und Unterregionen gut ausgestalten, ist erst mit dem Provider-Smoke (S51) belegt.

### 2026-10-19 – S42: Weltgeschehen sichtbar (F6, Meilenstein) und Abschluss F6

**Erledigt**
- Backend (additiv): `GET …/world-news` (`app/application/world_news.py`): bekannte Neuigkeiten (gesehenes Kommen und Gehen, Berichte `while-away`, von ihnen erzählte Offscreen-Ereignisse mit `heard`), letzte Sichtungen, Namen. `openapi.json` und `schema.d.ts` neu.
- Frontend: `features/world-news/WorldNewsPage` (`/campaigns/:id/news`, Navigation „Neuigkeiten“), `WhileAwayText` (`design/game/`) im Verlauf und auf der Seite, `momentText` in `lib/gameTime.ts`, `api/queries/worldNews.ts`.
- i18n: `news.*`, `whileAway.*`, `campaignNav.news` in `en` und `de`.
- Doku: Roadmap F6 „Ergebnis (S42)“ und „Abschluss F6“, Architektur §9.2, `feature-parity.md`, README, `AGENTS.md`, `frontend/AGENTS.md`, `sessions.md` (Hinweis zu S28).

**Tests**
- Backend neu: `test_world_news_lists_only_what_the_player_witnessed_or_was_told` (zuerst rot).
- Frontend neu: `src/features/world-news/WorldNewsPage.test.tsx` (4, davon einer für den Bericht im Verlauf); E2E `e2e/news.spec.ts` (1, axe und 375/768/1280 px).
- Abschluss Backend: `uv run ruff check .` grün; `ruff format --check` (195 Dateien) grün; `mypy app` (125 Dateien) grün; `uv run pytest -q` → 1049 bestanden, 12 übersprungen (externe Smoke-Tests ohne `RUN_EXTERNAL_AI_TESTS`).
- Abschluss Frontend: `npm run typecheck` grün; `npm run lint` grün (0 Warnungen); `npm test -- --run` → 221 bestanden (34 Dateien); `npm run build` grün inkl. `check-dist`; `npm run test:e2e` → 40 bestanden. `npm run check:api` meldet erwartungsgemäß den Diff gegen den letzten Commit (API erweitert); `generate:api` ist idempotent, `tests/api/test_openapi.py` grün.

**Paritätsstatus geändert:** FP-028 → MIGRATED (UI); NF-14 → MIGRATED (UI).

**Abweichungen von der Planung:** Roadmap F6 „Ergebnis (S42)“: „Gerüchte“ = bei der Rückkehr Gehörtes (kein eigenes Gerüchtesystem im Backend).

**Offen / Übertrag:** Kontextmenü der Karte und Ausgänge ziehen (S47); ein Gerüchtesystem wäre eine neue Funktion (Entscheidung des Nutzers).

**Commit-Vorschlag:** `feat: S42 world news – what the player saw or was told on returning (world-news view), last sightings, while-away report as a sentence; F6 complete`

**Nächste Session:** S21 (I1), danach S47 (F7)

---

### 2026-10-19 – S39: Regions- und Weltkarte, Favoriten, Schnellreise (F6, Meilenstein)

**Erledigt**
- Abhängigkeit `cytoscape@3.34.3` (Architektur §4, exakt gepinnt, eigene Typen).
- Frontend `features/map/`: `MapPage` (`/campaigns/:id/map`, Navigation „Karte“) mit Reitern Region, Welt, Favoriten; `MapGraph` (Cytoscape, dynamisch geladen, Farben aus Tokens, `aria-hidden`), `RegionView` und `WorldView` mit gleichwertigen Listen, `PlaceItem`, `FavoritesView`, `TravelDialog` (Vorschau, dann Reise). `api/queries/map.ts`. `Tabs` steuerbar, `shortMinutes` in `lib/numbers.ts`.
- i18n: `map.*`, `campaignNav.map` in `en` und `de`.
- Doku: Roadmap F6 „Ergebnis (S39)“, Architektur §4, `feature-parity.md`.

**Tests**
- Frontend neu: `src/features/map/MapPage.test.tsx` (7); E2E `e2e/map.spec.ts` (1: Bewegung, Karte mit Canvas und Liste, Favorit, Schnellreise nur per Tastatur, Weltansicht; axe und 375/768/1280 px).
- Abschluss Frontend: typecheck grün; lint grün (nach Verschieben eines Ref-Schreibens in einen Effekt); `npm test -- --run` → 217 bestanden (33 Dateien); build grün inkl. `check-dist`; `npm run test:e2e` → 39 bestanden. Backend unverändert seit S37 (1048 bestanden, 12 übersprungen).
- Rot gesehen: axe `label-content-name-mismatch` bei „Karte zeigen“; im vollen E2E-Lauf einmal ein Strict-Mode-Fehler, weil der gestreamte und der fertige Absatz kurz gleichzeitig im Verlauf stehen (Locator nimmt den letzten; betraf auch `guidance.spec.ts`).

**Paritätsstatus geändert:** FP-146 → MIGRATED; FP-148 → MIGRATED; FP-065, FP-066, FP-067 um UI-Tests ergänzt.

**Abweichungen von der Planung:** Roadmap F6 „Ergebnis (S39)“: Kontextmenü und Ausgänge per Shift-Drag mit S47; keine Begleiterauswahl bei der Schnellreise.

**Offen / Übertrag:** Kontextmenü der Karte und Ausgänge ziehen (Spielleiter, S47).

**Commit-Vorschlag:** `feat(frontend): S39 region and world map with Cytoscape and an equivalent keyboard list, fast travel with route preview, favorites`

**Nächste Session:** S42

---

### 2026-10-19 – S37: Fähigkeitswahl vollständig, Aktionsvorschläge, Quest-UI, Regeln & Darstellung (F6)

**Erledigt**
- Backend: `PUT …/quests/{id}` (Spielleitermodus) über `GameMaster.edit_quest`; Quest-Klassen umbenannt (`QuestDispositionChange`, `QuestDispositionReward`) gegen OpenAPI-Namenskollisionen. E2E-Fake: `#wörter` nur im Block des aktuellen Zugs (`<playerAction>`, `<narration>`), Antwort für `suggestions`. `openapi.json` und `schema.d.ts` neu.
- Frontend: `AbilitySelection` neu (Ablehnen je Option, Live-Region, Typkarten mit `AbilityType`), automatisches Öffnen in `CampaignLayout`, `AbilityGroup` im Bogen, `AbilitiesPanel` an der Eingabe (Klick setzt `[Name]`, Taste „A“), `SuggestionsButton`, Quest-Verwaltung (`QuestActions`, `QuestEditor`, Ziel per Hand), `features/rules/` (`RulesPage`, generisches `RuleFields`), Navigation „Regeln & Darstellung“. `Popover` steuerbar, `CampaignThemeSelect` nach `design/theme/`. Queries: `useActionSuggestions`, `usePauseQuest`, `useAbandonQuest`, `useCompleteObjective`, `useEditQuest`, `api/queries/rules.ts`.
- i18n: `abilities.*` (Ablehnen, Typen, Status), `adventure.abilities.*`, `adventure.suggestions.*`, `quests.*` (Verwaltung, Editor), `rules.*` (jedes Regelfeld), `campaignNav.rules` in `en` und `de`.
- Doku: Roadmap F6 „Ergebnis (S37)“, Architektur §9.2, `feature-parity.md`.

**Tests**
- Backend neu: `test_the_game_master_edits_a_quest_as_a_whole_and_it_stays_valid` (zuerst rot); im E2E-Server-Test: nach angenommenem Angebot bringt ein weiterer Zug kein neues (zuerst rot – das war der Übertrag), drei Vorschläge.
- Frontend neu: in `AbilitySelection.test.tsx` 4, `CharacterPage.test.tsx` 1, `AdventurePage.test.tsx` 4 (Panel, Vorschläge), `QuestsPage.test.tsx` 3, `src/features/rules/RulesPage.test.tsx` (5); E2E `e2e/guidance.spec.ts` (4, axe und Breiten für Fähigkeitswahl, Questverwaltung, Regeln). Angepasst: Tests, die die Wahl über den Bogen öffneten (öffnet jetzt selbst), Namen der Optionen verankert (`^Name`, wegen der Ablehnen-Knöpfe), E2E-Level-up ohne vorherigen Zug.
- Abschluss Backend: ruff, format, mypy (124 Dateien) grün; `uv run pytest -q` → 1048 bestanden, 12 übersprungen.
- Abschluss Frontend: typecheck, lint grün; `npm test -- --run` → 210 bestanden (32 Dateien); build grün inkl. `check-dist`; `npm run test:e2e` → 38 bestanden.
- Rot gesehen: Speichern der Regeln zeigte keinen Hinweis, weil `key={JSON.stringify(rules)}` das Formular neu einhängte und den `onSuccess` des Aufrufs verwarf (Key entfernt); axe `label-content-name-mismatch` bei „Ablehnung zurücknehmen“; OpenAPI teilte `Quest` in `-Input`/`-Output` (Namenskollision, siehe oben); Zeitlimit der automatisch öffnenden Wahl im vollen Lauf (5 s Wartezeit im Test).

**Paritätsstatus geändert:** FP-143 → MIGRATED; FP-151 → MIGRATED; FP-034 UI vollständig (bleibt MIGRATED, Legacy-UI-Test als Verhalten nachgebaut); FP-015, FP-025, FP-105 um UI-Tests ergänzt.

**Abweichungen von der Planung:** Roadmap F6 „Ergebnis (S37)“: neuer GM-Endpunkt für Quests; Vorschlag spielt den Zug sofort; Präfixhilfe ohne `/` und `\`.

**Offen / Übertrag:** keiner.

**Commit-Vorschlag:** `feat: S37 complete ability choice (declines, type cards, live status, opens on load, abilities panel with A hotkey), action suggestions, quest management with GM quest editor (PUT quests/{id}), rules & display page with narrator notes`

**Nächste Session:** S39

---

### 2026-10-19 – S33: Modul-Werkbank, Implantate, Zauber (F6)

**Erledigt**
- Backend (additiv): `CharacterSheet.spells` (`SpellLine`: Zauber, Kosten, `affordable`) und `CharacterSheet.implant_capacity`. E2E-Fake: „study the scroll“ → `spell_learned` „Spark“, `intent#I cast` → Zauber im Zug. `openapi.json` und `schema.d.ts` neu.
- Frontend: `Spells` und `Implants` im Charakterbogen (bei NPCs nur lesend), `WorkbenchDialog` (`?workbench=`) mit Knopf und optionalem Drag-and-drop, eingebaute Module unter dem Basis-Item statt lose im Inventar, Aktionsentwurf `?action=` in der Abenteuer-Ansicht, `SpellLine` im Verlauf. Queries `useSetImplant`, `useInstallModule`, `useRemoveModule`.
- i18n: `character.spells.*`, `character.implants.*`, `items.workbench.*`, `items.refused.slots_full`, `adventure.spell.*` in `en` und `de`.
- Doku: Roadmap F6 „Ergebnis (S33)“, Architektur §9.2, `feature-parity.md`.

**Tests**
- Backend neu: `test_the_sheet_names_each_spells_cost_whether_mana_suffices_and_the_implant_capacity` (zuerst rot), `test_the_script_teaches_spark_from_a_scroll_and_casts_it` (mit dem Fake geschrieben).
- Frontend neu: `src/features/character/Attachments.test.tsx` (5), `src/features/items/WorkbenchDialog.test.tsx` (4), in `AdventurePage.test.tsx` 2 (Zauber im Verlauf); E2E `e2e/attachments.spec.ts` (3, axe und Breiten für Zauber und Werkbank, Implantate bei 1280 px).
- Abschluss Backend: ruff, format, mypy (124 Dateien) grün; `uv run pytest -q` → 1047 bestanden, 12 übersprungen.
- Abschluss Frontend: typecheck grün; lint grün (nach Entfernen zweier Non-null-Assertions im Test); `npm test -- --run` → 193 bestanden (31 Dateien); build grün inkl. `check-dist`; `npm run test:e2e` → 34 bestanden.
- Nachweise der Abnahme „E2E: Modul einbauen, Zauber wirken“: `[FP-180] a module goes into a free slot at the workbench and comes out again`, `[FP-182] a learned spell is cast from the spell list as an action and spends mana`; Validierungsfehler: `[FP-180] a refused install says why`, `[FP-181] a full slot is refused with the reason`.

**Paritätsstatus geändert:** FP-180, FP-181, FP-182 um UI-Tests ergänzt (bleiben MIGRATED).

**Abweichungen von der Planung:** Roadmap F6 „Ergebnis (S33)“: Wirken als Entwurf in der Eingabe statt sofortigem Zug; zwei additive Felder am Charakterbogen.

**Offen / Übertrag:** keiner.

**Commit-Vorschlag:** `feat: S33 module workbench with optional drag and drop, implant slots and spell list on the sheet (spell cost and mana check from the backend), cast as a drafted action`

**Nächste Session:** S37

---

### 2026-10-19 – S31: Behälter, Crafting, Handel, Inventaraktionen (F6)

**Erledigt**
- Frontend `features/items/`: `ContainerDialog` (verschlossen mit beschriebenem Versuch und Wurfkarte, ungeöffnet erzeugt den Inhalt, offen: nehmen und einlegen), `CraftingDialog` (vier Modi, Werkplatz oder Ziel, Zutaten, Absicht, Art, Notizen; Ergebnis mit Begründung, Wurf, Erzählung, Dauer, Hergestelltem und Verbrauchtem), `TradeDialog` (Preise vom Backend, Mengen, Feilschen mit Wurf und Antwort, Abschluss mit Abrechnung, „Weniger annehmen“, Verweigerung, „Gehen“ beendet die Sitzung). Geöffnet über `?container=`, `?craft=`, `?trade=` (`src/lib/itemDialogs.ts`), angezeigt von `ItemDialogs` (`src/app/`). Szene: Öffnen, Benutzen, Ernten, Handeln, „Etwas herstellen“. Charakterbogen: `ItemActions` (Anzahl, Ablegen, Geben, Abteilen, Stapel zusammenlegen, Öffnen, Zerlegen). `api/queries/items.ts`. `RollCard` nach `design/game/` (mit `rollOfCheck`), `RefusalError` nach `design/primitives/`, `Dialog` mit `wide`.
- Backend (nur Test-Fake): `tests/e2e_server.py` antwortet auf `crafting:CraftCheck`/`crafting:CraftResult` (triviale Probe, „Twig Whistle“ aus nichts) und `barter` (Bestand auffrischen mit Honigglas, kauft das Brot des Startpakets).
- i18n: `items.*`, `adventure.scene.{trade,tradeWith,open,openThing,use,useStation,harvest,harvestThing,craft}` in `en` und `de`.
- Doku: Roadmap F6 „Ergebnis (S31)“, `feature-parity.md`.

**Tests**
- Frontend neu: `src/features/items/ItemDialogs.test.tsx` (8), in `CharacterPage.test.tsx` 3 (Inventaraktionen); E2E `e2e/items.spec.ts` (3, axe und Breiten für Crafting und Handel, Behälter bei 1280 px).
- Backend neu: `test_the_script_crafts_from_nothing_and_a_merchant_buys_bread_and_sells_honey` (zusammen mit den Fake-Antworten geschrieben, nicht vorher rot gesehen).
- Abschluss Backend: ruff, format, mypy (124 Dateien) grün; `uv run pytest -q` → 1045 bestanden, 12 übersprungen (sauberer Lauf ohne gleichzeitige Änderungen; ein Lauf davor meldete den Sitzungswächter, weil ich währenddessen Doku schrieb).
- Abschluss Frontend: typecheck grün; lint grün (nach Korrektur einer überflüssigen Zuweisung); `npm test -- --run` → 182 bestanden (29 Dateien); build grün inkl. `check-dist`; `npm run test:e2e` → 31 bestanden.
- Nachweise: E2E Crafting `[FP-083] [FP-155] something is crafted from the scene and lands in the inventory`, Handel `[FP-084] [FP-155] a trade: prices from the backend, quantities chosen, the settlement shown`, Behälter und Ablegen `[FP-082] [FP-081] a carried container takes things and gives them back; a stack is dropped`; Validierungsfehler je Dialog: `[FP-082] something carried goes into an open container; a refusal says why`, `[FP-083] an implausible attempt says why; an AI outage keeps the choices`, `[FP-084] a merchant who will not trade at all says why`, Unterdeckung `[FP-084] prices come from the backend; quantities, haggling and the settlement`.
- Rot gesehen: mein Test erwartete `conclude` nach einer Verweigerung – das Backend beendet die Sitzung dann selbst (Test korrigiert); axe `label-content-name-mismatch` bei „Put in“/„Put … in“ (jetzt „Einlegen“/„… einlegen“); falscher Regionsname im E2E.

**Paritätsstatus geändert:** FP-155 → MIGRATED; FP-081 bis FP-084 um UI-Tests ergänzt (bleiben MIGRATED).

**Abweichungen von der Planung:** Roadmap F6 „Ergebnis (S31)“: Dialoge über Suchparameter; keine eigenen Summen im Handelsdialog; ganze Stapel beim Nehmen und Einlegen.

**Offen / Übertrag:** keiner.

**Commit-Vorschlag:** `feat(frontend): S31 container, crafting and trade dialogs over every campaign view, inventory actions (drop, give, split, merge), fake AI crafting and barter for E2E`

**Nächste Session:** S33

---

### 2026-10-19 – S28: Gruppe, Fraktionen, NPC-Ansicht (F6)

**Erledigt**
- Übertrag-Prüfung: NPCs aus `npc_appear` (B8-09), NPC-Level-ups PROG-9 (B8-03) und NPC-Fertigkeiten nach `/respec_skills` (B8-04) sind seit S49 umgesetzt und getestet; nichts neu gebaut (Roadmap F6 „Ergebnis (S28)“).
- Backend (additiv): `GET …/actors/{id}/sheet` (Charakterbogen jeder sichtbaren Figur, `character_sheet(state, rules, actor_id)`), neues Feld `CharacterSheet.feelings` (Dispositionen gegenüber dem Spieler mit Label), `GET …/player/standings` (Wert und Rufstufe, `reached_tier` in `app/domain/story/factions.py`). `openapi.json` und `schema.d.ts` neu.
- Frontend: `features/party/PartyPage` (`…/party`), `features/factions/` (`FactionsPage`, `StandingForm`, `DeleteFactionDialog`; `…/factions`), NPC-Ansicht über `CharacterPage` unter `…/characters/:actorId` (nur lesend, `About` mit Beschreibung, Fraktion, Zielen, Erinnerungen, Gefühlen), Namen in der Szene verlinkt, Kampagnennavigation „Gruppe“ und „Fraktionen“. `api/queries/people.ts`. Formularbausteine nach `src/design/forms/` (`ListEditor`, `NumberField`, `LinesField`, `SelectField`, `FactionFields`). `Equipment` mit `readOnly`.
- i18n: `party.*`, `factions.*`, `character.about.*`, `campaignNav.{party,factions}`, `adventure.scene.sheetOf` in `en` und `de`.
- Doku: Roadmap F6 „Ergebnis (S28)“, Architektur §9.2, `feature-parity.md`.

**Tests**
- Backend neu: `test_every_visible_character_has_a_sheet_like_the_player` (zuerst rot), `test_the_players_standings_name_the_reached_reputation_tier` (zuerst rot).
- Frontend neu: `src/features/party/PartyPage.test.tsx` (4), `src/features/factions/FactionsPage.test.tsx` (6), in `CharacterPage.test.tsx` 2 (NPC-Ansicht); E2E `e2e/people.spec.ts` (2, axe und 375/768/1280 px). Angepasst: `[FP-020] [FP-034] a turn blocked by a level-up …` wartet auf die Optionen (`findByRole`), weil es im vollen Lauf einmal vor dem Laden klickte.
- Abschluss Backend: ruff, format, mypy (124 Dateien) grün; `uv run pytest -q` → 1044 bestanden, 12 übersprungen. Ein früherer Lauf meldete einen Fehler beim Teardown von `test_the_script_fights_whoever_is_present_and_the_npc_strikes_back`; Ursache (in S31 gefunden): der Sitzungswächter `_no_writes_outside_tmp_path` (`tests/conftest.py`) meldet Repository-Dateien, die sich während des Laufs ändern – ich hatte parallel Doku bearbeitet. Kein Testfehler; Schlussläufe ohne gleichzeitige Änderungen.
- Abschluss Frontend: typecheck, lint grün; `npm test -- --run` → 171 bestanden (28 Dateien); build grün inkl. `check-dist`; `npm run test:e2e` → 28 bestanden.
- Nachweise: E2E `[FP-142] [FP-041] a companion joins the party and their sheet opens read-only`, `[FP-144] [FP-046] factions show standings, take a new standing and a new faction`; Validierungsfehler `[FP-144] a new faction is created; a refused one keeps the form with the field error`, `[FP-144] a faction in use cannot be deleted; the dialog says why`, `[FP-142] a refused invitation says why`.

**Paritätsstatus geändert:** FP-142 → MIGRATED; FP-144 → MIGRATED.

**Abweichungen von der Planung:** Roadmap F6 „Ergebnis (S28)“: Übertrag schon erledigt; zwei additive Backend-Ansichten; keine Punktverteilung für Begleiter (kein Backend-Endpunkt).

**Offen / Übertrag:** keiner.

**Commit-Vorschlag:** `feat: S28 party page, factions page with standings and editing, read-only NPC sheet with feelings (actors/{id}/sheet, player/standings), shared form blocks in design/forms`

**Nächste Session:** S31

---

### 2026-10-19 – S26: Kampf-UI (F6)

**Erledigt**
- Backend (additiv): `SceneView.in_combat` (FP-097) und `SceneView.max_health` (Spieler und anwesende Figuren, `max_health` mit äußeren Modifikatoren wie im Bogen); `scene(state, rules)` in allen Aufrufern. E2E-Fake: `intent#I attack` greift die erste anwesende Figur an, `npc_turns` lässt sie zurückschlagen, `npc_narration` erzählt es; Platzhalter `{npc}` im `CyclingFake` (erste ID im Block `<characters>` des Prompts). `openapi.json` und `schema.d.ts` neu.
- Frontend `features/adventure/`: `AttackCard` (Würfel mit Theme-Effekt, Trefferwert, nötiger Wert, Abwehr, Treffer/Daneben mit Glyphe, Schaden, Gesundheit übrig, „Besiegt“, Flächenangriff mit Lage), Angriffe des Spielers nach der Erzählung des Zugs, NPC-Züge als eigener Abschnitt „Die anderen handeln“ mit ihren Angriffskarten. Szene: Hinweis „Im Kampf“, Lebensbalken für den Spieler und jede anwesende Figur. `numbers.ts` nach `lib/` (zweite Verwendung).
- i18n: `adventure.attack.*`, `adventure.npcTurn`, `adventure.scene.{inCombat,yourHealth,healthOf,healthValue}` in `en` und `de`.
- Doku: Roadmap F6 „Ergebnis (S26)“, `feature-parity.md`, Architektur §9.2.

**Tests**
- Backend neu: `test_the_scene_shows_the_combat_state_and_everyones_maximum_health` (zuerst rot), `test_the_script_fights_whoever_is_present_and_the_npc_strikes_back` (zuerst rot; dann rot, weil `intent#attack` auf das Wort „attacks“ im Prompt passte, und weil der Kampf ohne feindliche Figur sofort endet – richtiges Verhalten, der Test macht sie feindlich). Angepasst: `test_aboard_a_huge_vehicle_anywhere_in_its_region` (ruft `scene` direkt).
- Frontend neu: `src/features/adventure/Combat.test.tsx` (5), E2E `e2e/combat.spec.ts` (1, axe und 375/768/1280 px).
- Abschluss Backend: `uv run ruff check .` grün; `ruff format --check` grün; `mypy app` (124 Dateien) grün; `uv run pytest -q` → 1042 bestanden, 12 übersprungen (externe Smoke-Tests ohne `RUN_EXTERNAL_AI_TESTS`).
- Abschluss Frontend: typecheck, lint grün; `npm test -- --run` → 159 bestanden (26 Dateien); build grün inkl. `check-dist`; `npm run test:e2e` → 26 bestanden.
- Nachweise: E2E Kampfrunde `[FP-095] [FP-096] [FP-097] a combat round: attack card, the NPC strikes back, health bars and combat state`; Werte unverändert `[FP-095] an attack card shows attacker, target and every number of the answer unchanged`; NPC-Züge im Verlauf `[FP-096] the NPC turn follows in the story with its own attack card; a miss says so`.

**Paritätsstatus geändert:** FP-095, FP-096, FP-097 um UI-Tests ergänzt (bleiben MIGRATED).

**Abweichungen von der Planung:** Roadmap F6 „Ergebnis (S26)“ (zwei additive Felder an `SceneView`).

**Offen / Übertrag:** keiner (Angriffskarten älterer Züge mit der Zugliste in S50).

**Commit-Vorschlag:** `feat: S26 combat UI – attack cards, NPC turns in the story, health bars and combat state in the scene (SceneView.in_combat/max_health), fake AI fight for E2E`

**Nächste Session:** S28

---

### 2026-10-19 – S24: Zeit und Wetter, Weltprofil-Editor, Kalender (F6)

**Erledigt**
- Szene: `GameClock` (`features/adventure/`) zeigt Datum, Uhrzeit, Tagesabschnitt, Jahr (mit Jahresname), Jahreszeit, Feiertag, Licht und Wetter mit Exposition („drinnen – kein Wetter“, „hier gibt es kein Wetter“); Namen per Index aus Kalender und Region, Zahlen und Uhrzeit per `Intl`.
- `features/world-profiles/`: `/world-profiles` (Hauptnavigation „Weltprofile“) listet mitgelieferte (nur Kopieren) und eigene Profile (Bearbeiten, Kopieren, Löschen in den Papierkorb mit Bestätigung). `/world-profiles/new?from=<id>` und `/world-profiles/:id`: Editor mit jedem Feld von `WorldProfile` in Abschnitten (Allgemein mit Theme-Vorschau, Erzählvorgaben mit tonaler Skala, Spieler, Fraktionen mit Besitz, Beziehungen und Rufstufen, Kalender mit Startdatum, Regeln & Module mit Modulplatzarten, Bilder); 422 am Feld, Abschnitt markiert. `CalendarEditor` (Monate, Wochentage, Jahreszeiten mit Lichttexten, Feiertage, Tagesabschnitte; „Gregorianisch“ und „Von der KI erzeugen“). `/campaigns/:id/calendar` (Navigation „Kalender“): Kalender der laufenden Kampagne ersetzen, 403 ohne Spielleitermodus erklärt.
- Queries: `useWorldProfile`, `useUpdateWorldProfile`, `useDeleteWorldProfile`, `useDefaultCalendar`, `useGenerateCalendar`, `useReplaceCalendar`. `Field` mit `type` nach `design/primitives/`, `fieldMessages` nach `lib/fieldErrors.ts`, `profileIdOf` nach `lib/ids.ts`. `Tabs` bricht um. Haupt- und Kampagnennavigation bleiben eine Zeile und scrollen auf dem Telefon seitlich.
- i18n: `adventure.time.*`, `adventure.weather.*`, `worldProfiles.*`, `campaignCalendar.*`, `campaignNav.calendar`, `nav.worldProfiles`, `errors.game_master_mode_required` in `en` und `de`.
- Doku: Roadmap F6 „Ergebnis (S24)“, `feature-parity.md`, README, `AGENTS.md`, `frontend/AGENTS.md`.

**Tests**
- Eingangsprüfung (Stand S20): Frontend typecheck, lint, Vitest 137, build, Playwright 23 grün; Backend ruff, format, mypy grün, pytest 1040 bestanden, 12 übersprungen, 1 Fehler in `tests/unit/test_e2e_server.py` – lief, während ich Dateien im Repository änderte; der Sitzungswächter `_no_writes_outside_tmp_path` meldet das am letzten Test (Ursache in S31 gefunden), einzeln 4 bestanden.
- Neu: `src/features/adventure/GameClock.test.tsx` (4), `src/features/world-profiles/WorldProfiles.test.tsx` (13), E2E `e2e/world-profiles.spec.ts` (2, mit axe und 375/768/1280 px).
- Abschluss Frontend: `npm run typecheck` grün; `npm run lint` grün; `npm test -- --run` → 154 bestanden (25 Dateien); `npm run build` grün inkl. `check-dist`; `npm run test:e2e` → 25 bestanden. Backend unverändert (Stand Eingangsprüfung).
- Nachweise: Formatierung aus Indizes `[FP-070] [FP-071] date, time, segment, season and weather come from indices and world data` und `[FP-070] numbers and times follow the UI language, names stay world data`; Editor und Validierungsfehler `[FP-150] field errors of the backend show at their field and mark their section`; Löschen in den Papierkorb `[FP-150] deleting an own profile asks first and moves it to the trash`; KI-Ausfall beim Kalender `[FP-070] the calendar is replaced by the default one or generated by the AI; an outage says so`; E2E `[FP-150] [FP-070] a copied world profile is edited, saved, reloaded and moved to the trash`, `[FP-070] [FP-071] the scene shows time and weather; the calendar of a campaign is replaced in GM mode`.
- Rot gesehen: jsdom tippt nicht stückweise in `type="time"` (Test setzt den ganzen Wert); Theme-Name „fantasy“ in einer Test-ID (Lint); die versteckte Überschrift „Zeit und Wetter“ war ein zweites `h2` in der Szene (jetzt `aria-label`); bei 375 px schob die umbrechende Navigation die Erzählung aus dem Bild; zwei lange Tipp-Tests brauchen im vollen Lauf mehr als 5 s (20 s Grenze).

**Paritätsstatus geändert:** FP-070 → MIGRATED (UI ergänzt); FP-150 → MIGRATED; FP-071 um UI-Tests ergänzt.

**Abweichungen von der Planung:** Roadmap F6 „Ergebnis (S24)“: kein Backend-Feld nötig; Charaktervorlage nicht im Editor; `POST /world-profiles/{id}/fill` gibt es im Backend nicht.

**Offen / Übertrag:** keiner.

**Commit-Vorschlag:** `feat(frontend): S24 time and weather in the scene, world profile editor with every section, calendar editor (default, AI, by hand), campaign calendar replace, profiles to the trash`

**Nächste Session:** S26

---

### 2026-10-18 – S20: Charakterbogen, Inventar, Ausrüstung, Quests, Fähigkeitswahl (F5)

**Erledigt**
- Backend (additiv): `GET /campaigns/{id}/player/sheet` → `CharacterSheet` (`app/application/character_sheet.py`): effektive Attribute mit Probenbonus und Fertigkeiten, jeder Modifikator mit `source` und `origin` (Name von Gegenstand, Effekt oder Ort; neues Feld `Modifier.origin`, Standard `""`, nicht persistiert), maximale Gesundheit, XP-Schwelle, Punktepools, Bedürfnisse mit Spanne und aktueller Schwelle, alle 17 Plätze, Inventar mit Dingen. E2E-Fake (`tests/e2e_server.py`): „Iron Helm“ (Kopf) in jedem generierten Ort; Schlüssel `zweck#wörter` (neueste Nutzernachricht enthält die Wörter): „for work“ → Erzählung vom verlorenen Lamm → Questangebot; `abilities` mit sechs Optionen je Stufe. `openapi.json` und `schema.d.ts` neu.
- Frontend: Routen `/campaigns/:id` (Abenteuer), `…/character`, `…/quests` unter `CampaignLayout` (`src/app/`, Navigation „Kampagne“, Kampagnen-Theme für alle Ansichten). `ChoiceDialog` (`src/app/`) zeigt die offene Wahl über jeder Ansicht, gesteuert über `?choose=` (`src/lib/choice.ts`); `LockDialog` entfällt, ein 409 setzt nur den Parameter (einmal je Fehler).
- `features/character/`: `CharacterPage` (Name, Stufe, Volk/Klasse; Meter für Gesundheit, Erfahrung, Bedürfnisse mit Schwellenname; Status mit Restdauer per `Intl`; Attribute und Fertigkeiten in `ValueTable` mit Aufschlüsselung als Popover; Fertigkeit steigern; Fähigkeiten; Hinweis bei offener Fähigkeitswahl mit Knopf), `Equipment` (Plätze mit Ablegen, Inventar mit Anlegen, Platzwahl bei mehreren passenden Plätzen, Ablehnung als Text je Regelcode), `AbilitySelection` (Optionen erzeugen mit Lade- und Fehlerzustand und Retry, Auswahl als Umschaltknöpfe, `preselected`, Absenden nur bei genau `required`, 422 als Text, nächste Stufe direkt, danach schließt der Dialog).
- `features/quests/`: `QuestsPage` (Angebote, offene und abgeschlossene Quests, Leerzustand), `QuestDetails` (Ziele mit „erledigt“/„optional“, Belohnungen, geheime Notizen nie), `QuestOffers` (annehmen/ablehnen; Dialog schließt, wenn keine Angebote mehr offen sind).
- Szene: Knopf „Aufheben“ für Gegenstände (`POST …/things/{id}/move` an den Spieler).
- i18n: `campaignNav.*`, `choice.*` (ersetzt `adventure.lock.*`), `quests.*`, `abilities.*`, `character.*`, `slots.*`, `adventure.scene.pickUp*` in `en` und `de`.
- Doku: Roadmap F5 „Ergebnis (S20)“, Architektur §6.1 und §9.2, `frontend/AGENTS.md`, README, `AGENTS.md`, `feature-parity.md`.

**Tests**
- Eingangsprüfung: Frontend typecheck, lint, Vitest 116, build grün; Backend ruff, format grün, mypy und pytest liefen parallel zu den ersten Änderungen, der einzige Fehler war der OpenAPI-Drift-Test durch die bereits begonnene API-Änderung (danach neu erzeugt, grün).
- Backend neu: `tests/api/test_character_sheet.py` (2: `test_the_sheet_names_every_modifier_and_derives_every_value`, `test_the_sheet_of_an_unknown_campaign_is_404`; geschrieben nach dem Code, liefen sofort grün), `test_the_script_has_gear_to_find_quests_to_take_and_abilities_to_choose` (zuerst rot: kein Helm, dann kein Angebot).
- Frontend neu: `src/features/character/CharacterPage.test.tsx` (9), `src/features/character/AbilitySelection.test.tsx` (6), `src/features/quests/QuestsPage.test.tsx` (4), in `AdventurePage.test.tsx` 2 neu (Fähigkeitswahl aus gesperrtem Zug, Aufheben); E2E `e2e/character.spec.ts` (3). Angepasst: Quest-Fixture im S19-Test um `rewards` ergänzt (das Backend liefert es immer).
- Abschluss Backend: `uv run ruff check .` grün; `ruff format --check` grün; `mypy app` (124 Dateien) grün; `uv run pytest -q` → 1040 bestanden, 12 übersprungen (externe Smoke-Tests ohne `RUN_EXTERNAL_AI_TESTS`).
- Abschluss Frontend: `npm run typecheck` grün; `npm run lint` grün (0 Warnungen); `npm test -- --run` → 137 bestanden (23 Dateien); `npm run build` grün inkl. `check-dist: no secret-shaped values in the bundle`; `npm run test:e2e` → 23 bestanden. `npm run check:api` meldet erwartungsgemäß einen Diff gegen den letzten Commit (API bewusst erweitert).
- Nachweise der Phasenprüfungen:
  - Ausrüsten inkl. Fehlerfall: `[FP-043] an item is worn by click; the backend picks the slot and the sheet shows it`, `[FP-043] a refused slot says why and changes nothing` (422 `incompatible_slot` → „Iron Helm does not fit that slot.“), Platzwahl, Ablegen per Tastatur.
  - Questangebot annehmen/ablehnen: `[FP-090] an offer is accepted or declined on the quests page`; blockiert Züge wie im Backend: S19-Test (Bewegung) und E2E `[FP-090] [FP-020] [FP-143] a quest offer blocks the next turn until it is accepted` (echter 409 vom Backend öffnet den Dialog).
  - E2E gefundenes Item ausrüsten: `[FP-042] [FP-043] [FP-141] a found item is picked up and worn; the sheet fits every width` (axe und Überlauf bei 375/768/1280 px, Screenshots `frontend/test-results/screens/character-*.png`).
  - Fähigkeitswahl: Optionen erzeugen inkl. KI-Fehler `[FP-034] an AI outage while creating the options says so and can be retried`; genau `required` `[FP-034] the wrong number cannot be sent`; 422 sichtbar `[FP-034] a 422 of the backend is shown in the dialog and the choice is kept`; mehrere Stufen `[FP-034] options are created first, then exactly three are chosen, level after level`.
  - E2E Level-up: `[FP-034] [FP-020] after a level-up the abilities are chosen in the UI, then turns work again` (GM-Modus, `set_level` 3, zwei Stufen, die zweite nur per Tastatur, axe bei 375/768/1280 px, danach ein Zug mit Wurfkarte).
  - Modifikatoren: `[FP-031] the breakdown names the base, every modifier with its source, and the total`.
- Rot gesehen während der Arbeit: Extraktions-Prompt enthält den Spielertext nicht (Schlüssel jetzt über die Erzählung verkettet); `onSuccess` pro Aufruf bekam den `Actor` statt der nächsten Wahl, und nach der letzten Stufe war die Kind-Komponente schon abgebaut (Mutation jetzt im stehenbleibenden `AbilitySelection`, liefert die nächste Wahl); Lint fand nicht-null-Assertions und das Wort „journal“ (Theme-Name) in Tests; in Playwright zählt `pressed: false` auch Knöpfe ohne `aria-pressed`.

**Paritätsstatus geändert:** FP-141 → MIGRATED; FP-143 → PARTIAL (bearbeiten/pausieren/aufgeben S37); FP-034 UI-Basis nachgewiesen (bleibt MIGRATED, UI vollständig S37); FP-020, FP-033, FP-042, FP-043, FP-090 um S20-UI-Tests ergänzt (bleiben MIGRATED); NF-12 bleibt PLANNED (F5-Texte erledigt, F6–F7 offen).

**Abweichungen von der Planung:** Roadmap F5 „Ergebnis (S20)“: zusätzliche Backend-Ansicht `…/player/sheet`; Routen plus app-weiter `ChoiceDialog` statt Panels und `LockDialog`; Popover statt Tooltip; Aufheben in der Szene vorgezogen (für „gefundenes Item“); behobener S19-Fehler beim Schließen des Angebotsdialogs. Keine neuen Abhängigkeiten.

**Offen / Übertrag:** siehe „Offene Überträge“ (Aus F5), insbesondere FP-034 vollständig in S37.

**Commit-Vorschlag:** `feat: F5 character sheet with modifier breakdown (player/sheet view), inventory and gear slots with equip/unequip and pick up, quest page with offers, ability selection basis after level-up, campaign layout with a choice dialog over every view`

**Nächste Session:** S21

---

### 2026-10-18 – S19: Abenteuer-Ansicht (F4)

**Erledigt**
- Backend (klein, additiv): `SceneView.language` und `SceneView.ui_theme` (Kampagnensprache für `lang`, Theme des Weltprofils; Übertrag aus S18). E2E-Server: `CyclingFake` in `tests/e2e_server.py` antwortet je Zweck bzw. `Zweck:Schema` im Kreis, `{n}` macht generierte Namen eindeutig; damit spielen E2E-Tests Züge und Bewegungen in beliebiger Reihenfolge. `openapi.json` und `schema.d.ts` neu.
- Frontend `features/adventure/`: Route `/campaigns/:id` (Knopf „Spielen“ in der Kampagnenliste; nach „Neues Spiel“ direkt hierher, `GameStarted` entfällt). `StoryLog` (Verlauf mit `lang` der Kampagne, Spieleraktionen abgesetzt, Bewegungen als „Du gehst weiter nach …“, eigener Scrollbereich, der beim Erscheinen und bei neuem Text ans Ende springt), `ActionInput` (Enter sendet, Umschalt+Enter Zeilenumbruch, Präfixhilfe als Popover, Text bleibt bei Fehler und Abbruch), `TurnProgress` (Phase, „Zug abbrechen“, Antwort auf `awaiting_input`), `RollCard` (Würfel mit Theme-Effekt, Modifikatoren, Summe, SG, Ergebnisgrad; Werte unverändert aus Stream bzw. Zug), `ChangeSummary` (gruppiert nach Zeit, Charakter, Bedürfnissen, Inventar, Personen, Quests, Beziehungen, Welt; Pläne, Mysterien und versteckte Zähler ausgeblendet), `ScenePanel` mit Spielzeit aus Kalenderindizes (`src/lib/gameTime.ts`), Ort, Region, Personen, Dingen und `ExitList` (FP-064), `LockDialog` (FP-020, Quest-Angebote direkt beantworten), `CampaignThemeSelect`. `useTurn`: POST mit UUID als `client_turn_id`, SSE-Vorschau, Endstand per GET, gezielte Invalidierung; laufender Zug in `sessionStorage`, nach Neuladen folgt die Seite ihm erneut. aria-live nur mit fertigen Absätzen. Mobil (< 768 px): Knöpfe Geschichte/Szene, die Seite passt in die Höhe des Bildschirms (`useFitViewport`).
- Themes: `ThemeEffects.dice` mit `dice-ink`, `dice-digital`, `dice-phone` (`effects.css`, `DiceReveal`, auf `/_design`); `TextReveal` mit `animate` (vorhandener Text ohne Effekt); `ThemeProvider.setCampaign` und Überschreibung pro Kampagne (`campaign-theme:<id>`). `Dialog` ohne Trigger (vom Zustand geöffnet). `ApiError.detail`. `followTurn` mit `onConnect` (Replay setzt die Vorschau zurück).
- i18n: `adventure.*`, `campaigns.play`/`playOf`, `design.die` in `en` und `de`; `newGame.started.*` entfernt.
- Doku: Roadmap F4 „Ergebnis (S19)“, Architektur §6.1 und §9.2, `frontend/AGENTS.md`, README, `AGENTS.md`, `feature-parity.md`.

**Tests**
- Eingangsprüfung: Backend ruff, format, mypy grün, pytest 1035 bestanden, 12 übersprungen; Frontend typecheck, lint, Vitest, build grün.
- Backend neu: `test_the_scene_names_the_narration_language_and_the_display_theme` (zuerst rot), `test_the_cycling_script_plays_turns_and_moves_in_any_order` (zwei Spiele, je vier Züge und zwei Bewegungen).
- Frontend neu: `src/features/adventure/AdventurePage.test.tsx` (14), `src/features/adventure/changes.test.ts` (2), `src/lib/gameTime.test.ts` (1); E2E `e2e/adventure.spec.ts` (6). Angepasst: `NewGamePage.test.tsx` (nach dem Start in die Abenteuer-Ansicht), `e2e/new-game.spec.ts`, `sse.test.ts` (gemeinsamer `src/test/FakeEventSource.ts`), `theme.test.tsx` (Würfel-Variante im Manifest), Lint-Regel-Tests mit 30 s Zeitlimit (der erste ESLint-Start brauchte im vollen Lauf über 5 s und lief zweimal in die Zeitgrenze).
- Abschluss Backend: `uv run ruff check .` grün; `ruff format --check` (192 Dateien) grün; `mypy app` (123 Dateien) grün; `uv run pytest -q` → 1037 bestanden, 12 übersprungen (externe Smoke-Tests ohne `RUN_EXTERNAL_AI_TESTS`).
- Abschluss Frontend: `npm run typecheck` grün; `npm run lint` grün (0 Warnungen); `npm test -- --run` → 116 bestanden (20 Dateien); `npm run build` grün inkl. `check-dist: no secret-shaped values in the bundle`; `npm run test:e2e` → 20 bestanden. `npm run generate:api` ändert `schema.d.ts` nach dem Neuschreiben nicht mehr (`check:api` meldet erwartungsgemäß den Diff gegen den letzten Commit).
- Nachweise der Phasenprüfungen:
  - Kein Wert clientseitig berechnet: `[FP-003] the roll card shows the values of the answer unchanged` (Würfel 7, Summe 23, SG 31 — absichtlich keine stimmige Summe), Live-Wurf im Stream-Test; Spielzeit nur aus Indizes `[FP-070] names come from the world calendar by index, numbers and time from Intl`.
  - SSE Abbruch/Reconnect, Neuladen: `[FP-016] a reload during a turn follows it again and shows its final state` (Stream bricht ab, GET entscheidet), `[FP-017] cancelling keeps the typed text and says so`, die Reconnect-Tests in `sse.test.ts`; E2E `[FP-016] a reload during a turn ends on the backend’s final state` (eine Aktion im Verlauf, eine in der Ansicht, kein Doppel).
  - E2E 3 Züge + Bewegung je Theme: `[FP-140] [NF-15] three turns and a move in the {cyberpunk,fantasy,journal} theme` (axe ohne serious/critical, Screenshot `frontend/test-results/screens/adventure-<theme>-1280.png`); bei 375 px `[FP-156] at 375 px: three turns, a move, and input plus newest paragraph without scrolling` (Seite scrollt nicht, Eingabe und letzter Absatz im Bild, auch nach Bewegung; Screenshots `adventure-story-375.png`, `adventure-scene-375.png`).
  - aria-live gedrosselt: Stream-Test prüft, dass die Live-Region leer bleibt, solange der Absatz geschrieben wird, und erst den fertigen Absatz bekommt.
  - prefers-reduced-motion: E2E `[NF-15] with reduced motion every effect is a plain fade` (alle `effect-*`-Elemente laufen nur `effect-fade`).
  - Fehler mit Retry, Text bleibt: `[FP-140] an AI outage keeps the text and offers a retry with the same text`; Sperren-Dialog `[FP-020] …`; Ausgänge `[FP-064] …`; mobile Ansichten `[FP-156] on a phone, story and scene are two views to switch between`; Theme `[NF-15] the campaign shows its world profile’s theme; the player may override it`.
- Rot gesehen während der Arbeit: Testlauf hing, weil `useInvalidateCampaignState` jedes Mal eine neue Funktion lieferte und damit den Effekt des Zugs bei jedem Rendern neu startete und den laufenden Zug abbrach (jetzt `useCallback`); axe `scrollable-region-focusable` am Verlauf (jetzt fokussierbare Region „Bisherige Geschichte“); bei 375 px stand der Verlauf nach einer Bewegung nicht am Ende, weil er versteckt gescrollt wurde (jetzt springt er beim Sichtbarwerden ans Ende).

**Paritätsstatus geändert:** FP-140 → MIGRATED (UI ergänzt); FP-026 → MIGRATED (UI ergänzt); FP-156 → PARTIAL (mobile Navigation; Lightbox offen); NF-15 → MIGRATED; FP-016, FP-017, FP-020, FP-064 um S19-UI-Tests ergänzt (bleiben MIGRATED); NF-12 bleibt PLANNED (F4-Texte erledigt, F5–F7 offen).

**Abweichungen von der Planung:** Roadmap F4 „Ergebnis (S19)“: zwei Felder an `SceneView`; Verlauf nicht virtualisiert (erst messen); Wurfkarten nur für Züge dieses Tabs; Quest-Angebote im Sperren-Dialog beantwortbar, Fähigkeitswahl erst S37 (F6); E2E-Fake reihenfolgeunabhängig. Keine neuen Abhängigkeiten.

**Offen / Übertrag:** siehe „Offene Überträge“ (Aus F4). FP-002 und FP-027 sind in der Ansicht sichtbar (Ablehnung als Notiz, Intro als erster Eintrag), ohne eigene UI-Tests über die vorhandenen hinaus.

**Commit-Vorschlag:** `feat: F4 adventure view – story log in the campaign language, action input with prefix help, live narration over SSE with cancel and reload resume, roll cards with theme dice effects (dice-ink/digital/phone), grouped changes, scene panel with exits and lock dialog, mobile story/scene views, campaign theme from the world profile (SceneView.language/ui_theme), order-independent fake AI for E2E`

**Nachtrag (2026-10-18, nach Abschluss):** Fähigkeitswahl war fälschlich F5 zugeordnet; laut `sessions.md` gehört sie zu S37. Nutzerentscheidung: Basis vorgezogen nach S20, vollständig in S37 (Roadmap F5 Schritt 4 und F6-Liste, `sessions.md`, Startprompt F5, `feature-parity.md` FP-034 angepasst).

**Nächste Session:** S20 (F5)

---

### 2026-10-18 – S18: Neues Spiel und Weltprofil (F3)

**Erledigt**
- Backend (klein, additiv): `WorldProfile.ui_theme: Id | None` (Name `theme` war seit S12 das erzählerische Thema für die Prompts; Startprofile `frontier-fantasy` → `fantasy`, `salvage-station` → `cyberpunk`, nur Formatprüfung). `POST /world-profiles/{id}/character-check` (Attribute und Fertigkeiten mit Werten und Beschriftung, freie Punkte, Grenzen; speichert nichts; `new_player` in `app/domain/new_game.py` ist dieselbe Funktion wie beim Start). `RuleViolation.field` → 422 `errors` mit `loc`/`msg`/`type` (`invalid(exc, loc)`, `AppError.field_errors`), Schemafehler tragen zusätzlich `type`. Punkte unabhängig von der Reihenfolge der Anfrage (Senkungen zuerst; vorher wurde `{"strength": 15, "charisma": 9}` abgelehnt). Abbruch: `unless_disconnected` (`app/api/v1/progress.py`) wartet auf `http.disconnect` und bricht `POST /campaigns` ab (499 `cancelled`, Fortschritt `failed`, nichts gespeichert; `request.is_disconnected()` sieht den Disconnect hinter der HTTP-Middleware nicht). `ProgressEvent` als Modell in der OpenAPI. `openapi.json` und `schema.d.ts` neu.
- Frontend `features/new-game/`: Route `/new`, Knopf „Neues Spiel“ in der Kampagnenliste und im Leerzustand. Schritte Welt (Profilwahl mit „Mitgeliefert“/„Eigenes“, Startdatum aus dem Weltkalender, Kampagnenname, Erzählsprache mit Vorschlägen und freiem BCP-47-Code, Standard UI-Sprache, Theme-Vorschau) → Charakter (Vorlage des Profils, Klassen/Herkünfte als Vorschläge; „Weiter“ fragt den Check) → Punkte (Meter für freie Punkte, −/+ je Zeile; jede Änderung erst nach Zustimmung des Backends übernommen, Ablehnung als Feldfehler an der Zeile, `aria-disabled` statt `disabled`, damit der Fokus bleibt) → Zusammenfassung (Start, „Als Weltprofil speichern“). Generierung: SSE `followProgress` (`src/api/sse.ts`) mit benannten Phasen, empfangenen Zeichen, Abbrechen (AbortController für Anfrage und Stream, auch beim Verlassen der Seite); danach Intro mit `lang` der Kampagne und Weg zur Kampagnenliste. 422 des Starts springt zum Schritt des ersten Feldfehlers.
- Weltprofil speichern (FP-048): Dialog mit Name (ID daraus), Theme aus der Registry oder App-Standard mit Live-Vorschau, Startdatum (Monat, Tag nach Monatslänge, Stunde), Charakter als Vorlage; danach ist das neue Profil gewählt. `ThemePreview` (`src/design/theme/`) zeigt ein Theme in einem eigenen `data-theme`-Kasten, ohne die Seite umzuschalten. `src/lib/calendar.ts` (Startdatum ↔ `{day_index, minute}`, wie `date_of` im Backend).
- i18n: `newGame.*`, `themePreview.*`, `fieldErrors.*`, `errors.cancelled`, `campaigns.newGame`/`startFirst` in `en` und `de`. `FieldError.type` im Client.
- Doku: Roadmap F3 „Ergebnis (S18)“, Architektur §6.1 und §9.2, `frontend/AGENTS.md`, README, `AGENTS.md`, `feature-parity.md`.

**Tests**
- Eingangsprüfung: Backend ruff, format, mypy, pytest grün (Stand S17); Frontend typecheck, lint, Vitest, build grün.
- Backend neu (`tests/api/test_new_game_form.py`, 12 Tests): `test_shipped_profiles_name_their_display_theme`, `test_the_display_theme_is_optional_and_only_its_format_is_checked`, `test_the_character_check_shows_pools_bounds_and_the_defaults`, `test_lowering_one_attribute_pays_for_raising_another_in_any_order` (BUG-07), `test_a_rule_error_of_the_check_names_its_field` (4 Fälle), `test_the_character_check_of_an_unknown_profile_is_404`, `test_a_new_game_with_too_many_points_names_the_field`, `test_schema_errors_carry_their_type_for_translation`, `test_a_new_game_whose_client_left_is_cancelled_and_stores_nothing` (roher ASGI-Aufruf mit Disconnect während der Generierung; zuerst rot: die Anfrage lief weiter). Angepasst: `test_422_is_problem_details_without_input_echo` (`type` im Fehler). Zusätzlich gegen einen echten uvicorn geprüft: Client bricht nach 1 s ab → 499, keine Kampagne.
- Frontend neu: `src/features/new-game/NewGamePage.test.tsx` (13 Tests), `src/lib/calendar.test.ts` (2); E2E `e2e/new-game.spec.ts` (4).
- Abschluss Backend: `uv run ruff check .` grün; `ruff format --check` (192 Dateien) grün; `mypy app` (123 Dateien) grün; `uv run pytest -q` → 1035 bestanden, 12 übersprungen (externe Smoke-Tests ohne `RUN_EXTERNAL_AI_TESTS`).
- Abschluss Frontend: `npm run typecheck` grün; `npm run lint` grün (0 Warnungen); `npm test -- --run` → 99 bestanden (17 Dateien); `npm run build` grün inkl. `check-dist: no secret-shaped values in the bundle`; `npm run test:e2e` → 14 bestanden. `npm run check:api` meldet erwartungsgemäß einen Diff gegen den letzten Commit (API bewusst geändert); erneutes `generate:api` ändert die Datei nicht mehr.
- Nachweise der Phasenprüfungen:
  - 422-Feldfehler → Felder: `[FP-047] a 422 of the start puts each field error back at its step` (Sprache zurück in Schritt 1, `aria-invalid`, Beschreibung), `[FP-047] a character the backend refuses stays on the character step with the field error`, `[FP-047] points come from the backend; a refused change shows its error at the row` (Fokus bleibt auf „+“).
  - Fortschrittsanzeige: `[FP-149] all steps, then the generation with its named phases and the intro` (Phasen „Region: …“, empfangene Zeichen, Stream geschlossen).
  - Abbruch: `[TI-14] cancelling aborts the request and returns to the summary with the choices kept` (Anfrage abgebrochen, Stream zu, Hinweis, Eingaben erhalten) plus Backend-Test oben.
  - Verständliche Fehler: `[FP-149] an AI outage keeps the summary and says so`, `[FP-149] a failed profile list shows its error with the request id`.
  - Profile speichern/laden: `[FP-048] …` (Komponente, 2) und E2E `[FP-048] a world profile is saved with theme and start date and can be chosen again` (Tage folgen der Monatslänge wie im Legacy-Smoke, nach Neuladen wählbar, Theme und Startdatum übernommen).
  - Theme mit Live-Vorschau: `[NF-15] the preview shows the chosen world profile’s theme without switching the page`, `[NF-15] an unknown theme id falls back silently to the app default`; Dialog-Vorschau im `[FP-048]`-Test.
  - Kampagnensprache: `[NF-12] the narration language defaults to the UI language and takes any code` (`pt-BR`, Intro mit `lang`).
  - E2E komplettes neues Spiel mit Fake-KI (Nachbau `new-game.smoke`): `[FP-149] a complete new game through the form, listed after a reload`; Tastatur: `[FP-149] the form works with the keyboard alone`.
  - Responsiv 375/768/1280 px mit axe: `[FP-149] every step passes axe and fits 375, 768 and 1280 px` (Welt, Charakter, Punkte, Zusammenfassung, Dialog; Screenshots `frontend/test-results/screens/new-game-*-{375,768,1280}.png`).
- Rot gesehen während der Arbeit: Punkte-Schritt lief bei 375 px 244 px über (implizite Grid-Spalte wuchs auf die Breite der abgeschnittenen Beschreibung; jetzt `grid-cols-1`); der Speichern-Dialog startete über das Portal das Spiel mit (React-Submit bubbelte in das Formular des Schritts; jetzt `stopPropagation`); der Abbruch wurde nicht erkannt, weil `instanceof DOMException` über Realms scheitert (jetzt nach `name`); Stundenauswahl bei 375 px abgeschnitten (jetzt untereinander).

**Paritätsstatus geändert:** FP-149 → MIGRATED; FP-048 → MIGRATED (UI ergänzt); FP-047, FP-076, NF-13 um S18-Tests ergänzt (bleiben MIGRATED); NF-12 und NF-15 bleiben PLANNED (S18-Teile erledigt; offen F4–F7-Texte bzw. Kampagnenansicht im Theme, Effekte).

**Abweichungen von der Planung:** Roadmap F3 „Ergebnis (S18)“: Feldname `ui_theme`; zusätzliche kleine Backend-Ergänzungen (Charakter-Check, Feldpfad und `type` im 422, Abbruch beim Schließen, `ProgressEvent` in der OpenAPI, Reihenfolge-Fehler der Punkte behoben); Startdatum nur über das Weltprofil; nach dem Start Intro statt Abenteuer-Ansicht (F4); Abbruch nicht im E2E (Fake-Skript). Keine neuen Abhängigkeiten.

**Offen / Übertrag:** S19: Kampagnenansicht im Theme ihres Weltprofils (`worldTheme`, braucht `ui_theme` in einer Kampagnen-Antwort) und `campaignOverride`; nach dem Start in die Abenteuer-Ansicht. Später: eigene Weltprofile löschen/bearbeiten (S24), Abbruch auch für `…/move` mit `progress_id`. Beschriftungen von Attributen und Fertigkeiten kommen englisch aus `defs/` (Weltdaten, nicht übersetzt).

**Commit-Vorschlag:** `feat: F3 new game – four-step form (world, character, points, summary) with backend-checked points and field errors, SSE progress with cancel (backend stops the generation), save as world profile with display theme (WorldProfile.ui_theme) and live preview, E2E new game with the fake AI`

**Nächste Session:** S19 (F4)

---

### 2026-10-18 – S17: App-Shell, Kampagnen, Diagnose (F2)

**Erledigt**
- Routing (`src/app/App.tsx`): `/` Kampagnen, `/campaigns/:id/snapshots` Spielstände, `/settings`, `/diagnostics`, `*` „Seite nicht gefunden“ in der Shell; `/_design` weiter nur Dev. `AppShell` mit Skip-Link, App-Name als Link, Hauptnavigation (`NavLink`, `aria-current`), KI-Banner; jede Seite hat eine `h1`.
- ErrorBoundary: `ErrorPage` als `errorElement` an der Wurzel und an einer pfadlosen Kind-Route (Shell bleibt stehen), nutzt `ErrorState` (Text je `code`, `request_id`, Neu laden); 404 der Router → `NotFoundPage`. QueryClient wiederholt nur Netzwerk-/Serverfehler (max. 2), keine 4xx.
- Queries: `src/api/queries/campaigns.ts` (Liste, Kampagne, Spielstände; Löschen, Spielstand sichern, Wiederherstellen mit gezielter Invalidierung), `src/api/queries/system.ts` (`/health`, `/ai/health`).
- Kampagnen (FP-100, NF-06): Liste in Backend-Reihenfolge (zuletzt gespielt zuerst) mit „Zuletzt gespielt“ über `Intl.DateTimeFormat` und Zugzahl (ICU-Plural), Skeleton, Fehler mit `request_id` und Retry, Leerzustand „Noch kein Abenteuer“; Löschen mit Bestätigungsdialog („In den Papierkorb“), Fehler bleiben im Dialog, Toast nach Erfolg.
- Spielstände (FP-101): Liste neueste zuerst mit Grund (`manual`, `autosave`, `pre-restore`, `pre-migration` übersetzt), Zug und Datum; „Spielstand sichern“; Wiederherstellen mit Bestätigung (Hinweis auf den `pre-restore`-Stand), Toast nach Erfolg.
- KI-Status (FP-152): Banner bei `unconfigured`/`misconfigured` mit Link zur Diagnose; Diagnose-Ansicht mit Backend (Status, Version, Datenordner beschreibbar) und KI (Status, Anbieter mit Modell, Zuordnung je Zweck, Konfigurationsfehler), jeweils eigene Lade- und Fehlerzustände, keine Secrets.
- Einstellungen: UI-Sprache (NF-12; Namen per `Intl.DisplayNames` in der jeweils eigenen Sprache, `setLanguage` speichert `ui-language`) und App-Standard-Theme (NF-15; `ThemeSwitcher` nach `src/design/theme/` verschoben).
- Primitives: `Dialog` mit `actions`/`closeLabel`, `buttonClass()` für Links, `Panel` beschriftet seine Region über die Überschrift.
- E2E-Umgebung: `backend/tests/e2e_server.py` (nur `APP_ENV=test` + `AI_FAKE_SCRIPT`, keine `.env`, leeres `AI_PROVIDERS`, `--write-script` aus `tests/scripts.py`), Test `backend/tests/unit/test_e2e_server.py`; `frontend/playwright.config.ts` startet Backend (8765) und Vite (5174, Proxy auf 8765) mit frischem Temp-Datenordner, ein Worker.
- i18n: `nav.*`, `notFound.*`, `aiBanner.*`, `campaigns.*`, `snapshots.*`, `settings.*`, `diagnostics.*`, `ui.cancel`, `ui.theme` in `en` und `de`.
- Doku: Roadmap F2 „Ergebnis (S17)“, Architektur §14, `frontend/AGENTS.md` (Stand, §4, §10), README, `AGENTS.md`, `feature-parity.md`.

**Tests**
- Eingangsprüfung: Frontend typecheck, lint, Vitest 58, build grün. Backend erst nach `uv sync --all-groups` im Worktree lauffähig (`ruff` fehlte), dann ruff, format, mypy grün, pytest 1021 bestanden, 12 übersprungen, 1 Fehler (Repo-Schreibwächter in `tests/conftest.py`, weil parallel Frontend-Dateien entstanden; einzeln grün, siehe unten).
- Abschluss Frontend: `npm run typecheck` grün; `npm run lint` grün (0 Warnungen); `npm test -- --run` → 84 bestanden (15 Dateien); `npm run build` grün inkl. `check-dist: no secret-shaped values in the bundle`; `npm run check:api` ohne Diff; `npm run test:e2e` → 10 bestanden (gegen das Backend mit Fake-KI).
- Abschluss Backend: ruff, format (191 Dateien), mypy (123 Dateien) grün; `uv run pytest -q` → 1023 bestanden, 12 übersprungen (externe Smoke-Tests ohne `RUN_EXTERNAL_AI_TESTS`). Hinweis: Läuft gleichzeitig etwas, das im Repo schreibt (Frontend-Build, Editor), meldet der Schreibwächter einen Fehler beim gerade laufenden Test; zweimal beobachtet, beide Male einzeln und im ungestörten Gesamtlauf grün.
- Nachweise der Phasenprüfungen:
  - Laden/Fehler mit `request_id`/leer/Erfolg je Ansicht: Kampagnen `[NF-06] shows a skeleton …`, `[NF-06] a failed list shows the message for its code, the request id and a retry`, `[NF-06] without campaigns the empty state says so`, `[NF-06] lists campaigns in backend order …`; Spielstände `[FP-101] shows a skeleton …`, `[FP-101] an unknown campaign shows not_found with the request id`, `[FP-101] a failed snapshot list shows its error and request id`, `[FP-101] without snapshots the empty state …`, `[FP-101] lists snapshots newest first …`; Diagnose `[FP-152] shows skeletons …`, `[FP-152] each failed part shows its own error and request id`, `[FP-152] shows version, data folder and AI status …`; Mutationen `[FP-100] a failed delete stays in the dialog with the request id`, `[FP-101] a failed restore stays in the dialog with the request id`; Route `[TI-07] a route error shows the message for its code and the request id`.
  - Löschen mit Bestätigung: `[FP-100] delete asks first; cancel keeps the campaign` (Fokus zurück auf den Auslöser), `[FP-100] confirming moves the campaign to the trash …`; E2E `[FP-100] deleting asks first and moves the campaign to the trash` (Escape, Fokusrückgabe, nach Reload weg).
  - E2E Kampagne anlegen → Reload → vorhanden: `[NF-06] a created campaign is listed and still there after a reload` (Anlegen über die API mit Fake-KI, siehe Abweichungen).
  - E2E Snapshot wiederherstellen: `[FP-101] a snapshot is saved and restored with the keyboard alone` (danach erscheint „Vor einer Wiederherstellung“).
  - Banner: `[FP-152] says the AI is not configured …`, `[FP-152] says the configuration is invalid`, `[FP-152] stays hidden when the AI is configured or its status is unknown`; E2E `[FP-152] without a provider the banner says so …`.
  - Tastatur: E2E-Abläufe für Spielstände, Löschen und Banner→Diagnose nur mit Tab/Enter/Escape (`tabTo`), dazu `[FP-100] the whole delete flow works with the keyboard alone`.
  - axe ohne serious/critical: `[NF-06] every route passes axe and fits 375, 768 and 1280 px` (fünf Routen × drei Breiten, kein Überlauf, Screenshots unter `frontend/test-results/screens/`, dazu offener Löschdialog).
  - Sprache und Theme: `[NF-12] switching the UI language re-renders at once and is kept`, E2E `[NF-12] … kept over a reload`; `[NF-15] the app default theme is chosen here and kept`, E2E `[NF-15] the app default theme from the settings applies to the campaign list`.
  - Fake nur im Test: `test_refuses_without_a_test_environment_and_a_fake_script`, `test_the_written_script_starts_several_new_games_without_a_provider` (ein gesetztes `AI_PROVIDERS` wird ignoriert, `/ai/health` bleibt `unconfigured`).
- Rot gesehen während der Arbeit: Der Diagnose-Test fand die Regionen „Backend“/„KI“ nicht, weil `Panel` seine Überschrift nicht als Namen setzte (behoben im Primitive); der Banner-Test „Status unbekannt“ prüfte zunächst, bevor die Fehlerantwort da war (jetzt mit `settled()`).

**Paritätsstatus geändert:** NF-06 → MIGRATED; FP-152 DEFERRED → MIGRATED (als Diagnose-Ansicht); FP-100 und FP-101 um die UI-Tests ergänzt (bleiben MIGRATED); NF-12 und NF-15 bleiben PLANNED (S17-Teile erledigt).

**Abweichungen von der Planung:** Roadmap F2 „Ergebnis (S17)“: Kampagnen werden in den E2E-Tests über die API angelegt (neues Spiel braucht F3); Fake-Start als Skript unter `backend/tests/` statt Schalter in `app/`; E2E gegen Vite statt `docker compose` bis I1 (Architektur §14); Mutationsfehler im Dialog statt Toast; zusätzlich „Spielstand sichern“; kein Umbenennen; Kampagnen-Theme erst mit S18. Keine neuen Abhängigkeiten.

**Offen / Übertrag:** S18: Knopf „Neues Spiel“, Kampagnenansicht im eigenen Theme (`campaignOverride`/`worldTheme`), E2E-Anlegen über die Oberfläche. Später: Umbenennen. Jeder E2E-Lauf hinterlässt einen kleinen Ordner `ai-rpg-e2e-*` im Temp-Verzeichnis (frische Daten pro Lauf; das System räumt ihn auf).

**Commit-Vorschlag:** `feat(frontend): F2 app shell – routing with error boundaries, campaign list with delete to trash, snapshots save/restore, AI status banner, diagnostics view, settings for UI language and default theme, E2E against the real backend with the fake AI`

**Nächste Session:** S18 (F3)

---

### 2026-10-18 – S16: Designsystem mit Theme-System (F1)

**Erledigt**
- Theme-System (NF-15, F-05): Pflicht-Tokens und Kontrast-Paare in `src/design/tokens.ts` (Flächen, Rahmen, Fokus, Text, Akzente Aktion/Hervorhebung/KI, Semantik, fünf Ergebnisgrade, drei Schriftrollen, Radien, Schatten, Textur, Bewegung); Tailwind-„Preset“ `src/design/theme.css` (`@theme inline reference`, Standardpalette entfernt); `data-theme` am `<html>`; `ThemeProvider`/`useTheme` mit Rangfolge Kampagnen-Überschreibung → Weltprofil → App-Standard (`localStorage` `app-theme`) und stillem Rückfall; Registry `src/themes/index.ts` (eine Zeile pro Theme), Standard in `src/themes/default.ts`.
- Themes `fantasy` (Nacht/Tinte/Pergament, Glut/Gold, Arkan; Literata, Cinzel, Source Sans 3; Papierkörnung), `cyberpunk` (Bildschirm, Neon; IBM Plex Sans, Orbitron, JetBrains Mono; Scanlines), `journal` (Papier, blaue Tinte, Nachrichtenblasen; Lora, Caveat, Inter; Punktraster). Schriften über `@fontsource`, per dynamischem Import nur für das aktive Theme. Begründung der Schriftwahl in `frontend/AGENTS.md` §4.
- Effekt-Grundlage `src/design/effects/`: Text `ink`, `typewriter`, `message`; Hervorhebung `glow-arcane`, `glow-neon`, `marker`; alle endlich, ohne Farbe außer Tokens, unter `prefers-reduced-motion` nur Opazität. Komponenten `TextReveal`, `Highlight`.
- Primitives in `src/design/primitives/`: Button, Panel, Dialog/Tabs/Tooltip/Popover (Radix), Badge, OutcomeBadge, Meter, Toast (`ToastProvider`, `useToast`), Skeleton, EmptyState, ErrorState, InlineFieldError.
- Dev-Route `/_design` (nur `import.meta.env.DEV`, nicht im Bundle) mit Theme-Umschalter und allen Primitives in allen Zuständen.
- ESLint: kein Farbwert und kein Theme-Name als Literal in `src/**` außer `src/themes/**`; Test-Fixtures sind von der i18n-Regel ausgenommen.
- i18n: `ui.*`, `outcome.*` (alle zehn Grade), `design.*` in `en` und `de`.
- Doku: `frontend/AGENTS.md` §4 (Tokens, Theme-Charaktere, Schriftwahl, Anleitung „Theme anlegen/entfernen“), Architektur §4 und §6.1, Roadmap F1 „Ergebnis“, README, `AGENTS.md`.

**Tests**
- Eingangsprüfung (nach dem Einholen von `main` mit F0): typecheck, lint, 22 Vitest-Tests und build grün.
- Abschluss Frontend: `npm run typecheck` grün; `npm run lint` grün (0 Warnungen); `npm test -- --run` → 58 bestanden (11 Dateien); `npm run build` grün inkl. `check-dist: no secret-shaped values in the bundle` (Bundle ohne `DesignPage`); `npm run check:api` ohne Diff; `npm run test:e2e` → 4 bestanden.
- Backend (unverändert): ruff, format, mypy grün; `uv run pytest -q` → 1021 bestanden, 12 übersprungen (externe Smoke-Tests ohne `RUN_EXTERNAL_AI_TESTS`).
- Nachweise der Phasenprüfungen:
  - Tastatur: `[NF-15] traps focus inside while open`, `[NF-15] Escape closes and returns focus to the trigger`, `[NF-15] the close button closes and returns focus as well` (`Dialog.test.tsx`); `[NF-15] arrow keys move between tabs and wrap around`, `[NF-15] Tab leaves the tab list for the active panel` (`Tabs.test.tsx`). Gegenprobe: Mit `modal={false}` wird der Fokusfallen-Test rot.
  - Generischer Theme-Test: `[NF-15] every registered theme passes the generic theme check` (`e2e/design.spec.ts`: Pflicht-Tokens, alle 20 Text-Paare ≥ 4,5:1 (kleinster Wert der Paletten > 5:1), axe ohne serious/critical, kein Überlauf und Screenshots bei 375/768/1280 px), `[NF-15] open overlays pass axe in every theme`, `[NF-15] … has a valid manifest …` (`theme.test.tsx`). Gegenprobe: Ein gelöschtes Token (`--radius-lg`) und ein zu heller Text (`--text-muted` 2,07:1) in `journal` werden rot gemeldet.
  - Umschalten: `[NF-15] /_design offers every registered theme and switches without reload`, `[NF-15] switching changes data-theme in place …`, `[NF-15] unknown or removed ids fall back silently`, `[NF-15] campaign override before world profile before app default`.
  - Kein Farbwert, kein Theme-Name: `[NF-15] flags colour values and theme names outside src/themes` (`scripts/eslint-theme-literals.test.ts`).
  - Meter und Ergebnisgrade: `[NF-15] exposes value and a text alternative …`, `[NF-15] <grad> carries text, not only colour` (alle zehn Grade), `[NF-15] grades that share a colour still read differently`.
- Nachweis Test-Theme: Ordner `src/themes/probe/` (Kopie von `journal` mit eigener ID und Aktionsfarbe) plus die Zeile `export { default as probe } from './probe/theme'` angelegt; typecheck und lint grün, `theme.test.tsx` 11 bestanden (mit `probe`), `e2e/design.spec.ts` 3 bestanden mit Screenshots `probe-375/768/1280.png`. Danach Ordner und Zeile gelöscht. Prüfsumme über `git status`, `git diff` und alle Dateien unter `src`, `e2e`, `scripts`, `eslint.config.js` vorher und nachher identisch (`a97dc76c7a6419d8`), also keine andere Datei geändert.

**Paritätsstatus geändert:** keiner. NF-15 bleibt PLANNED (S16-Teil erledigt, offen S17 Standard-Theme in den Einstellungen, S18 `WorldProfile.theme`, S19 Effekte der Abenteuer-Ansicht).

**Abweichungen von der Planung:** Roadmap F1 „Ergebnis (S16)“ und Architektur §6.1 „Umsetzung“: Registry als Re-Export-Zeile, Theme-Namen aus dem Manifest als i18n-Schlüssel; Kontrastprüfung im Browser-Test statt eigenständigem Skript; zusätzliches Primitive `OutcomeBadge`; Toast ohne Radix; kein DropdownMenu (noch kein Bedarf); keine Spacing-Tokens je Theme. Neue Abhängigkeiten nur aus Architektur §4 (Radix, `@fontsource`, `@axe-core/playwright`).

**Offen / Übertrag:** S17: Standard-Theme und Sprache in den Einstellungen (Theme-Umschalter dann aus `design/demo` nach `design` oder `features/settings` verschieben); S18: `worldTheme` aus `WorldProfile.theme`, Überschreibung pro Kampagne; S19: Effekte in der Abenteuer-Ansicht, Würfel-Varianten (`dice-ink`, `dice-digital`, `dice-phone`) mit der Wurfkarte in F4. Hinweis: Die lazy Dev-Route `/_design` erzeugt in Vite eine Konsolenwarnung „No `HydrateFallback` element“ (harmlos, nur Dev).

**Commit-Vorschlag:** `feat(frontend): F1 design system – theme system with fantasy, cyberpunk and journal themes, semantic tokens, self-hosted fonts per theme, effect variants, Radix-based primitives, state components, dev-only /_design with theme switcher, generic theme check (tokens, contrast, axe), lint against colour values and theme names`

**Nächste Session:** S17 (F2)

---

### 2026-10-18 – S15: Frontend-Gerüst (F0)

**Erledigt**
- `frontend/`: Vite 8, React 18, TypeScript 5.9 strict (`noUncheckedIndexedAccess`), Tailwind 4 (`@tailwindcss/vite`), TanStack Query, React Router 7, i18next/react-i18next; Node 24 in `.nvmrc`, `package-lock.json`. Dev-Proxy `/api` → `BACKEND_URL` (Standard `http://127.0.0.1:8000`), Bind `127.0.0.1`.
- `src/api/schema.d.ts` aus `backend/openapi.json` (`npm run generate:api`, deterministisch; `npm run check:api` = generieren + `git diff --exit-code`).
- `src/api/client.ts`: `apiRequest` unter `/api/v1`, `ApiError` (`status`, `code`, `title`, `errors`, `requestId` aus Body oder `X-Request-ID`), `fieldErrors()` für 422, `network_error` (Status 0), Nicht-Problem-Antworten, Abbruch per `AbortSignal`.
- `src/api/sse.ts`: `followTurn` – Ereignisse weiterreichen, nach jedem Streamende Endstand per GET, Reconnect solange `running` (max. 3).
- `src/i18n/`: `en` (Quelle, Fallback) und `de`, Sprache aus `localStorage` (`ui-language`), sonst Browser, sonst `en`; `<html lang>` folgt; fehlende Schlüssel warnen in Dev. Fehlertexte `errors.<code>`.
- `src/app/`: `App` (QueryClient, Router), leere `AppShell` (Skip-Link, Titel, `<main>`), `ErrorPage` als Route-`errorElement`.
- ESLint (flat, `typescript-eslint` strict, React Hooks) mit Regel gegen fest eingebaute JSX-Texte; `scripts/check-dist.mjs` läuft nach jedem `npm run build` und bricht bei `OPENROUTER`, `sk-or-`, `api_key`, `AI_PROVIDERS` oder dem Backend-Kanarienwert ab.
- Playwright-Konfiguration mit Dev-Server, `e2e/shell.spec.ts`.
- `backend/tests/conftest.py`: Der Wächter „keine Schreibzugriffe außerhalb `tmp_path`“ überspringt jetzt `node_modules`, `dist`, `test-results`, `playwright-report`, `coverage` (sonst langsamer Scan und Fehlalarm, sobald Frontend-Werkzeuge laufen).

**Tests**
- Frontend: `npm run typecheck` grün; `npm run lint` grün (0 Warnungen); `npm test -- --run` → 22 bestanden (6 Dateien); `npm run build` grün inkl. `check-dist: no secret-shaped values in the bundle`; `npm run check:api` ohne Diff; `npm run test:e2e` → 1 bestanden.
- Nachweise der Phasenprüfungen: `[TI-07] 422 carries field errors keyed without "body"`, `[TI-07] 409 pending_choice`, `[TI-07] 503 ai_unavailable …`, `[TI-07] a network failure becomes network_error with status 0`, `[TI-07] a break-off fetches the final state with GET instead of trusting the stream`, `[TI-07] a break-off while the turn still runs reconnects …`, `[NF-12] de and en catalogs have the same keys`, `[NF-12] flags JSX text and literal labels`, `[TI-07] finds secret-shaped values in nested bundle files`.
- Backend (Eingangs- und Abschlussprüfung): ruff, format (189 Dateien), mypy (123 Dateien) grün; `uv run pytest -q` → 1021 bestanden, 12 übersprungen (alle externe Smoke-Tests ohne `RUN_EXTERNAL_AI_TESTS`; die Zahl stieg seit B8 durch die Provider-Smoke-Commits). Der erste Lauf meldete einen Fehlalarm des Repo-Wächters, weil parallel Frontend-Dateien entstanden; nach dem Ausschluss der Frontend-Werkzeugordner grün.

**Paritätsstatus geändert:** TI-07 → MIGRATED (Tests `[TI-07]` in `frontend/src/api/*.test.ts`); NF-12 bleibt PLANNED (Gerüst fertig, Sprachumschalter S17, Bildschirmtexte F2–F7).

**Abweichungen von der Planung:** Roadmap F0 „Ergebnis (S15)“ (Generierung aus `backend/openapi.json`, Reconnect-Strategie, Ereignis-Payloads als `unknown`, Lint ohne Zusatz-Plugin, Playwright erst gegen Dev-Server); Architektur §4 Frontend (TypeScript 5.9 wegen Peer-Abhängigkeiten, Tailwind 4 CSS-first, React Router 7, MSW 3).

**Offen / Übertrag:** F1: Tailwind-„Preset“ als `@theme`-CSS, `@axe-core/playwright`. F2: E2E gegen das Backend mit Fake-KI, Sprachumschalter (S17). `index.html` trägt den App-Namen als festen `<title>` (kein JSX; i18n-Titel mit den Bildschirmen).

**Commit-Vorschlag:** `feat(frontend): F0 scaffold – Vite, React 18, strict TS, Tailwind, TanStack Query, React Router, i18n en/de, OpenAPI-generated types, API and SSE clients, Vitest/MSW/Playwright, lint against hard-coded UI text, bundle secret check`

**Nächste Session:** S16 (F1)

---

### 2026-10-14 – S49: Härtung und Paritätsabnahme Backend (B8)

**Erledigt**
- Arbeitsliste A: B8-01 „während du weg warst“ (`living.while_away`, Sichtungen `living.sight`, `VisitLocation.mode`), B8-02 `PUT …/calendar` (`SetCalendar`), B8-03/04 NPC-Progression per KI (`npc_progression`, `RaiseAttributes`, `IncreaseSkill.amount`), B8-05 `teleport_thing`, B8-06 `/time` mit Ereignissen, B8-07 `Season.vegetation`/`interior` im Ortsbild, B8-08 Fahrzeuge „large“/„huge“ aus `generate_region` mit Zielen in ausstehenden und bekannten Regionen (`vehicles.aboard`, `VehicleInfo.whole_region`, Szene `aboard`, Regionswechsel bei Ankunft), B8-09 Hintergrundjob `flesh_out` für `Actor.sketch`.
- Arbeitsliste B: B8-10 Fortschritt per SSE (`app/core/progress.py`, `progress_id`, `GET /progress/{id}/events`), B8-11 bestätigt, B8-12 Bildjobs in `DATA_DIR`, B8-13 Händler ohne Ausgerüstetes, B8-14 lange Sprünge je Tagesabschnitt, B8-15 bestätigt, B8-16 geprüft.
- Low-Fund behoben: 413 `payload_too_large` ab 16 MiB. Docker: Build geprüft, Hänger nicht reproduzierbar (Docker-Desktop-Proxy), Suite im neuen Image grün.
- Sicherheitsreview: Secrets-Scan (Arbeitskopie und History), suiteweite Kanarien-Prüfung (`tests/conftest.py`), Pfad-Fuzzing (`tests/api/test_path_fuzzing.py`), SEC-01 bis SEC-06; keine High/Critical-Funde.
- Performance (`tests/integration/test_performance.py`): Zug ~90 ms ohne KI-Zeit (vorher ~470 ms; `HistoryEntry` frozen und in Kopien geteilt, Schema-JSON gecacht), 4,8-MB-Spielstand ~60 ms.
- Parität: keine P0–P2-Zeile mehr `PLANNED`; `GET …/actors/{id}/points` für Charakterbogen und Statistikseite.
- Bericht `docs/reports/2026-10-14-B8-haertung-paritaet.md`; Roadmap, Architektur §9.2/§10/§12, README, `AGENTS.md`, `backend/AGENTS.md` aktualisiert.

**Tests**
- Backend: `uv run pytest -q` → 1015 bestanden, 7 übersprungen (macOS und Linux-Container aus dem neu gebauten Image); ruff, format (188 Dateien), mypy (123 Dateien) grün.
- Neu: Tests zu allen B8-Punkten (siehe Roadmap), Pfad-Fuzzing, Kanarien-Selbsttest, Performance, Fortschritt (`tests/api/test_progress.py`), Körperlimit, Prompt-Snapshots `npc_progression`, `npc_details` (geändert: `image_prompt`, `generate_calendar`, `generate_region`).

**Paritätsstatus geändert:** FP-028, FP-048, FP-070, FP-130, FP-162, FP-026, FP-140–FP-151, FP-154, FP-155, FP-159, NF-14, TI-05, TI-06 → Backend MIGRATED, UI → Sxx; FP-042, FP-051, FP-068, FP-081, FP-087, TI-08, TI-14 → MIGRATED; FP-156, FP-157, FP-160 → UI → Sxx; EX-03 Inhalte → EXCLUDED.

**Abweichungen von der Planung:** Roadmap B8 „Abweichungen (B8)“, Architektur §9.2, §10, §12.

**Offen / Übertrag:** siehe Bericht B8 §6.

**Commit-Vorschlag:** `feat(backend): B8 hardening and parity – while-you-were-away, calendar replacement, NPC progression, thing teleport, seasonal image texts, generated large and huge vehicles, NPC details, generation progress, persistent image jobs; suite-wide canary watch, path fuzzing, body limit, performance budget`

**Nächste Session:** S15 (F0)

---

### 2026-10-14 – S46: Bilder, Upload, Item in Währung, NPC-Bearbeitung (B7) und Abschluss B7

**Erledigt**
- `app/persistence/images.py`: Prüfung per Bytes und Struktur (PNG, JPEG, WebP, GIF), Markup-Signaturen, 10 MiB, `ImageStore` unter `images/`.
- Gateway: `ImageRequest`/`ImageResult`, `images_enabled`, `generate_image` (LiteLLM `aimage_generation`, nur Route `image`, nur base64); `FakeGateway` mit Skript `image`.
- `app/application/images.py`: Jobs (Prompt `image_prompt` → Bild → Prüfung → `SetImage` unter dem Lock), Upload, Auslieferung; API `app/api/v1/images.py`.
- FP-086 `currency_conversion`/`convert_to_currency`; FP-050 `PUT …/npcs/{aid}` (`UpdateActor`, Spielleitermodus).
- Phasenabschluss B7: README, `AGENTS.md`-Phasentabelle, `backend/AGENTS.md`, Roadmap-Status, Parität, Bericht `docs/reports/2026-10-14-B7-spielleitung-systeme-bilder.md`.

**Tests**
- Backend: `uv run pytest -q` → 986 bestanden, 8 übersprungen (externe Smoke-Tests ohne `RUN_EXTERNAL_AI_TESTS`, Symlink-Test ohne Windows-Entwicklermodus); ruff, format (183 Dateien), mypy (121 Dateien) grün.
- Neu: `tests/api/test_images.py` (17), Prompt-Snapshot `image_prompt`.

**Paritätsstatus geändert:** FP-049, FP-050, FP-086, FP-130, FP-131, FP-133 → MIGRATED.

**Abweichungen von der Planung:** Roadmap B7 „Abweichungen (B7)“ (S46-Punkte), Architektur §7.2, §9.2, §12.

**Offen / Übertrag:** siehe Bericht B7 §5.

**Commit-Vorschlag:** `feat(images): S46 image jobs via the routed image provider, safe uploads, item to currency, NPC editing` (oder ein Sammelcommit für B7, siehe Bericht)

**Nächste Session:** B8 oder F0 nach Wahl des Nutzers

---

### 2026-10-14 – S45: Lorebooks, Mysteries, Plotprompts, Story-Tools, Ortsbearbeitung (B7)

**Erledigt**
- `domain/story/lorebooks.py` (Import SillyTavern, Wortgrenzen, Budget), `GameState.lorebooks`, Lore in `base_context` jedes Prompts; API `…/lorebooks*`.
- Mysteries: Änderung `mystery` → `NoteMystery` mit Grenzen aus `CampaignRules`, private Threads im Spielzustand, Hinweis an die Erzählung bei voller Kapazität, Hintergrundjob `mysteries` (Prompt `mystery_cleanup`).
- Plot: `domain/story/plot.py`, Hintergrundjob `plot` (Prompt `plot_analysis`, Schema `PlotPlan`), Notizen im Spielzustand; `GET …/story/plot`.
- Story-Tools `…/story/{mysteries,scenes,scheduled}` mit Suche und Paginierung; `PUT …/locations/{lid}`, `PUT …/regions/{rid}` (Spielleitermodus, `UpdateRegion`).
- Neue Regeln `lore_tokens`, `plot_interval`, `mystery_cleanup_interval`, `max_mystery_threads`, `max_open_mysteries`; Felder `GameState.plot`, `mysteries_checked` (additiv).

**Tests**
- Backend: `uv run pytest -q` → 967 bestanden, 8 übersprungen (externe Smoke-Tests ohne `RUN_EXTERNAL_AI_TESTS`, Symlink-Test ohne Windows-Entwicklermodus); ruff, format, mypy (118 Dateien) grün.
- Neu: `tests/integration/test_story.py` (7), `tests/api/test_story_api.py` (7); `test_proposals.py` um `mystery`; Prompt-Snapshots `plot_analysis`, `mystery_cleanup`.

**Paritätsstatus geändert:** FP-024, FP-074, FP-075, FP-093, FP-094, FP-105, FP-161 → MIGRATED.

**Abweichungen von der Planung:** Roadmap B7 „Abweichungen (B7)“ (S45-Punkte), Architektur §9.2, §10.

**Offen / Übertrag:** keine neuen.

**Commit-Vorschlag:** `feat(story): S45 lorebooks with whole-word matching and budget, mysteries with limits and cleanup, plot notes, story tools, location and region editing`

**Nächste Session:** S46

---

### 2026-10-14 – S44: Fahrzeuge, Ortsgefahr, feindliche Ankünfte, versteckte NPCs (B7)

**Erledigt**
- `domain/world/vehicles.py`: Abfahrt (`DepartVehicle`, Änderung `vehicle_departs`), keine Ausgänge unterwegs, Ankunft genau einmal in `AdvanceTime` (`vehicle-arrived`).
- `domain/world/danger.py`: effektive Gefahr, Fraktionsmatrix, Halbwertszeit-Kurve aus `defs/location_danger.yaml`, `plan_arrival`; `CampaignService._hostile_arrival` mit Prompt `hostile_arrival` und `arrival_commands`; Änderung `danger_level`; `Region.danger_modifier` (additiv).
- `domain/hiding.py`: `CheckHidden` am Zugende und bei Ankunft, `Intent.search` mit `TurnService._search`, Änderung `hide` (`TryToHide`), Aufdecken bei Angriff (`resolve`) und Tod.
- Prompts: `intent` (Suche, Rückfrage), `game_state` (Fahrzeuge), neu `hostile_arrival`; Snapshots erneuert.

**Tests**
- Backend: `uv run pytest -q` → 947 bestanden, 8 übersprungen (externe Smoke-Tests ohne `RUN_EXTERNAL_AI_TESTS`, Symlink-Test ohne Windows-Entwicklermodus); ruff, format, mypy (114 Dateien) grün.
- Neu: `tests/integration/test_hazards.py` (9: TIME-5, HIDE-1/4/5/6/7/8, Gefahr), `tests/api/test_hazards_api.py` (4: HIDE-2/3, Ankunft über `/move`, TIME-5 über Züge); `test_proposals.py` um `vehicle_departs`, `danger_level`, `hide` erweitert (gültig, Referenz, Grenze, Typfehler).

**Paritätsstatus geändert:** FP-052, FP-068, FP-073 → MIGRATED; BUG-10 behoben; FP-161 Fahrzeugstatus über die Szene.

**Abweichungen von der Planung:** Roadmap B7 „Abweichungen (B7)“ (S44-Punkte), Architektur §9.2.

**Offen / Übertrag:** KI-Generierung von Fahrzeugen, Fahrzeug-Regionen und ausstehende Regionen als Fahrziel; `Region.danger_modifier` nur per Bearbeitung.

**Commit-Vorschlag:** `feat(world): S44 vehicles with exactly-once arrivals, location danger and hostile arrivals (BUG-10), hidden NPCs and perception`

**Nächste Session:** S45

---

### 2026-10-14 – S43: Spielleitermodus, Admin-Werkzeuge, Präfixe, Zugsteuerung, Export (B7)

**Erledigt**
- Regeln pro Kampagne: `GameState.rules` (additiv), `CampaignService.rules_of`, `GET/PUT …/rules`; Schalter `game_master_mode`, `rp_mode` (FP-167), `ask_player` (FP-019).
- Fehlercode `game_master_mode_required` (403) für alle Spielleiter-Werkzeuge, auch `!`.
- `POST …/admin/commands` mit 13 Werkzeugen (FP-162) über neue Domänen-Commands `Revive`, `SetLevel`, `SetNeed`, `SetLastSeen`, `ResetSkills`, `ForgetAbilities`, `SetRules`; Verlaufseintrag `admin`, in Prompts ausgeblendet. `GET …/admin/npcs` (FP-161).
- Zug: `!!` (FP-008), `@`/`@@`/`@@@` (FP-010, Prompt `generic_prompt`, Schema `GameMasterAnswer`), `<N>`/`<f>` (FP-005), Rückfrage der KI (FP-019, `Intent.question`), `awaiting_input` mit `POST …/turns/{tid}/input`, Abbruch `POST …/turns/{tid}/cancel` (FP-017).
- Export `GET …/export?format=json|markdown` (FP-166).

**Tests**
- Backend: `uv run pytest -q` → 922 bestanden, 8 übersprungen (externe Smoke-Tests ohne `RUN_EXTERNAL_AI_TESTS`, Symlink-Test ohne Windows-Entwicklermodus); ruff, format, mypy (111 Dateien) grün.
- Neu: `tests/api/test_game_master.py` (32, mit PROG-1 in S46: 33), darunter 403 je Werkzeug und je Spielleiter-Präfix, ALT-3, ALT-4..6, ALT-7, ALT-11. Geändert: `test_alt2_creative_mode_needs_the_game_master_and_still_validates` erwartet 403.

**Paritätsstatus geändert:** FP-005, FP-008, FP-010, FP-017, FP-019, FP-162, FP-166, FP-167 → MIGRATED; FP-161 → PARTIAL (Fahrzeugstatus S44, Plotanalyse S45). FP-160 bleibt PLANNED (Client, F7).

**Abweichungen von der Planung:** Roadmap B7 „Abweichungen (B7)“ (S43-Punkte), Architektur §9.1, §9.2, §9.3.

**Offen / Übertrag:** NPC-Fertigkeiten nach `/respec_skills` neu verteilen (Legacy per KI); Slash-Syntax und Namensauflösung im Client (F7).

**Commit-Vorschlag:** `feat(gm): S43 game master mode – per-campaign rules, admin tools, !!/@ prefixes, roll controls, awaiting input, turn cancel, export`

**Nächste Session:** S44

---

### 2026-10-14 – Review B6: Nachbesserungen (Hintergrundjobs, Offscreen, Windows)

**Anlass:** Code-Review von Commit 473275b, Umsetzung vom Nutzer freigegeben („mach“).

**Erledigt**
- Hintergrundjobs halten den Kampagnen-Lock nicht mehr während der KI-Aufrufe; ein Zugstart bricht den laufenden Job ab; veraltete Ergebnisse werden über die Versionsprüfung verworfen (`background_jobs.py`, `turn_service.py`).
- Offscreen: Ortsliste nur Region der Kandidaten plus einen Ausgang weiter (`offscreen_places`); handlungsunfähige NPCs ausgeschlossen.
- Kontingent wichtiger NPCs pro Region wie Legacy (0–4): `RegionPlan.important_npcs` → `Region.important_npcs`, Prompt `expand_location` nennt freie Plätze, Überzählige werden zurückgestuft (`important_left`).
- Zugbudget: Slop-Rewrites bekommen nur die Aufrufe, die Extraktion und NPC-Züge nicht brauchen (`TurnService._spare`, `deslop(attempts=…)`); vorher konnten Gegner im Kampf ihren Zug verlieren.
- Extraktion liest die Original-Erzählung, der Slop-Rewrite ändert nur den Wortlaut (Abweichung von Legacy, begründet in Roadmap B6).
- Verbotene Namen für `npc_appear` (FP-089): Reparatur-Retry in der Extraktion (`appear_problems`, `StructuredRequest.soft_check`), danach Ablehnung `banned_name` in `to_commands` für alle Quellen.
- Windows: Suite nativ lauffähig (conftest `socketpair`, `encoding="utf-8"`, tiktoken in den Gateway-Tests offline, Symlink-Test überspringt ohne Recht); Produktfehler `fsync_dir` unter Windows behoben.

**Tests**
- `uv run pytest -q` → Linux-Container 891 bestanden, 7 übersprungen (externe Smoke-Tests ohne `RUN_EXTERNAL_AI_TESTS`); Windows nativ 890 bestanden, 8 übersprungen (zusätzlich der Symlink-Test ohne Entwicklermodus). ruff, format, mypy grün.
- Neu: `test_the_world_follows_the_prose_the_player_read_not_its_rewrite`, `test_a_character_the_story_introduces_never_keeps_a_banned_name` (beide mit dem alten Verhalten rot), `test_prose_rewrites_never_take_the_calls_the_enemies_need` (mit dem alten Code handelt der Wolf nicht), `test_the_player_is_never_locked_out_and_a_stale_job_result_is_dropped` (schlägt mit dem alten Code mit `Campaign is busy` fehl), `test_offscreen_asks_only_able_characters_about_nearby_places`, `test_important_characters_stay_within_the_region_quota`. Snapshot `expand_location` aktualisiert.
- Nicht eigens getestet: der Abbruch des laufenden Jobs beim Zugstart (Kostenersparnis; die Korrektheit sichert die Versionsprüfung).

**Paritätsstatus geändert:** keiner (NF-14 bleibt PLANNED bis S42).

**Offen:** Kein Provider-Smoke-Test der B6-Prompts (braucht Freigabe). Handel: `_held()` zählt das persönliche Inventar des Händlers mit (Legacy-Verhalten UNBEKANNT).

### 2026-10-14 – S41: NPC-Simulation II – Ziele und Offscreen-Aktionen (B6 l, NF-14, FP-029) und Abschluss B6

**Erledigt**
- `Actor.important` (aus der Generierung), `Actor.last_offscreen`, `Journey.errand`, `GameState.offscreen_checked` (alle additiv); Commands `OffscreenUpdate`, `CheckOffscreen`; Regel `offscreen_npcs` (5, wie Legacy).
- Hintergrundjob `offscreen` (zuerst, vor Zusammenfassungen und Kurzbeschreibungen): um 07:00 und 19:00 handeln bis zu 5 wichtige NPCs abseits des Spielers in einem Aufruf (`tasks/offscreen.j2`, Schema `ai/schemas/offscreen.py`). Änderungen über `apply_changes` am Ort des NPCs, Positivliste, nichts erreicht den Spieler; Reiseziel → Besorgung mit Reisezeit, danach wieder Tagesablauf; Verlaufseintrag `offscreen`.
- Hintergrundjobs vereinfacht: Jeder Job liefert den neuen Zustand oder `None`; gezählt werden beantwortete Aufrufe.
- Phasenabschluss B6: README-Status, `AGENTS.md`-Phasentabelle, `backend/AGENTS.md`, Roadmap-Status, Parität (Überträge FP-026, FP-048, TI-14, EX-03 begründet), Bericht `docs/reports/2026-10-14-B6-spielsysteme-lebendige-welt.md`.

**Tests**
- Backend: `uv run pytest -q` → 885 bestanden, 7 übersprungen (externe Smoke-Tests, Grund: ohne `RUN_EXTERNAL_AI_TESTS`); unit 583, integration 143, api 100; ruff, format (165 Dateien), mypy (109 Dateien) grün.
- Abnahme S41: `test_important_characters_act_at_the_checkpoints_through_the_same_validation`, `test_offscreen_respects_the_background_budget_and_is_reproducible`; Prompt-Snapshot `offscreen`.
- Ein Zwischenlauf meldete 1 Fehler, weil während des Laufs Doku geändert wurde (Wächter „tests wrote outside tmp_path“); der Wiederholungslauf ohne Änderungen ist grün.

**Paritätsstatus geändert:** FP-029 → MIGRATED; NF-14 Teil II erledigt (bleibt PLANNED bis S42).

**Abweichungen von der Planung:** Roadmap B6, S41-Punkt; Architektur §10. NPC-Level-ups (PROG-9) wurden nicht mit S41 umgesetzt → B7.

**Offen / Übertrag:** siehe Bericht §5 (TI-14, EX-03, S42, B7-Punkte, kein Provider-Smoke-Test für B6).

**Commit-Vorschlag:** `feat(world): S41 offscreen actions of important NPCs – goals, errands with travel time, validated changes, background budget` (oder ein Sammelcommit für B6, siehe Bericht)

**Nächste Session:** S43 (B7) oder Frontend ab F0 nach Wahl des Nutzers

---

### 2026-10-14 – S40: NPC-Simulation I – Tagesabläufe und Bewegung (B6 l, NF-14)

**Erledigt**
- `Actor.routine`, `Actor.journey`; Invarianten für Routinen- und Reiseziele.
- `app/domain/world/living.py`: Welt-Tick in `AdvanceTime`, Abfahrt mit stabilem Versatz ohne Kampagnen-RNG, Bewegung Ausgang für Ausgang mit Reisezeit, Verlaufseinträge am Ort des Spielers.
- Routen auch über Stubs für NPCs (`shortest_route(explored_only=False)`).
- Tagesabläufe aus der Ortsgenerierung (Namen der Region geprüft); `GET …/actors/{aid}`.

**Tests**
- Backend: `uv run pytest -q` → 882 bestanden, 7 übersprungen (externe Smoke-Tests, Grund: ohne `RUN_EXTERNAL_AI_TESTS`); ruff, format, mypy (108 Dateien) grün.
- Abnahme: nachts zu Hause, tagsüber bei der Arbeit, Weg kostet Reisezeit, reproduzierbar ohne RNG-Verbrauch in `tests/integration/test_living_world.py` (5).

**Paritätsstatus geändert:** NF-14 Teil I erledigt (bleibt PLANNED bis S41/S42).

**Abweichungen von der Planung:** Roadmap B6, S40-Punkt; Architektur §9.2, §10.

**Offen / Übertrag:** Zwischenabschnitte bei langen Zeitsprüngen (ponytail-Kommentar), Ziele und Offscreen-Aktionen (S41), Anzeige (S42).

**Commit-Vorschlag:** `feat(world): S40 living world – NPC routines and deterministic movement over exits with travel time`

**Nächste Session:** S41

---

### 2026-10-14 – S38: Schnellreise, Favoriten, Karten-Endpunkte (B6 i)

**Erledigt**
- `app/domain/world/routes.py`: kürzeste Route (Dijkstra) über erkundete Orte; Schnellreise nur zu besuchten, erreichbaren Zielen (BUG-08).
- `POST …/fast-travel` und Vorschau; gemeinsamer Ankunftsablauf mit `/move` (Erinnerungen, Party, Begleiter, Zeit, Besuch, Ereignisse).
- Reiseprosa im Zug schlägt Schnellreise zu entfernten Zielen vor (`travel.fast_travel`).
- Favoriten (`SetFavorite`), Karten-Daten `app/domain/world/maps.py` (Region, Welt).

**Tests**
- Backend: `uv run pytest -q` → 877 bestanden, 7 übersprungen (externe Smoke-Tests, Grund: ohne `RUN_EXTERNAL_AI_TESTS`); ruff, format, mypy (107 Dateien) grün.
- `tests/api/test_fast_travel.py` (8): FAST-1, -2, -3/-4, -7, BUG-08, Karten und Favoriten.

**Paritätsstatus geändert:** FP-065, FP-066 (Endpunkte), FP-067 → MIGRATED; BUG-08 behoben.

**Abweichungen von der Planung:** Roadmap B6, S38-Punkt; Architektur §9.2.

**Offen / Übertrag:** FAST-5/FAST-6/TIME-6 („Während du weg warst“) → S42; Story-Teleport → B7; Kartendarstellung → S39.

**Commit-Vorschlag:** `feat(world): S38 server-checked fast travel with shortest routes, favorites, region and world map data`

**Nächste Session:** S40

---

### 2026-10-14 – S36: Erzählqualität, Sprachlisten, Hintergrundjobs (B6 g, k)

**Erledigt**
- Sprachlisten unter `app/domain/defs/lang/en|de/` (`defs.load_lang`); Namenssperren, Tropen und Slop-Erkennung pro Kampagnensprache; fehlende Sprache → Detektor aus, Warnung `language_list_missing`.
- `app/domain/story/slop.py` (Wörter, N-Gramme mit Stoppwörtern, Regexe, ppm) und `app/application/prose.py` (Rewrite mit Versuchsobergrenze, immer Text); im Zug nach der Erzählung.
- Prompt-Guidance (`GameState.player_guidance`, API) und Szenenzusammenfassungen im Prompt (`storySoFar`, Rohverlauf ab dem letzten Szenenende).
- `app/application/background_jobs.py`: Szenenzusammenfassungen und Kurzbeschreibungen nach jedem Zug, Lane `background` mit Deckel.
- Prompts `slop_remover`, `scene_summary`, `short_descriptions` mit Snapshots.

**Tests**
- Backend: `uv run pytest -q` → 869 bestanden, 7 übersprungen (externe Smoke-Tests, Grund: ohne `RUN_EXTERNAL_AI_TESTS`); ruff, format, mypy (105 Dateien) grün.
- `tests/integration/test_background.py` (12) inklusive Budget-Test der Hintergrundjobs und Sprach-Fallback.

**Paritätsstatus geändert:** FP-021, FP-022, FP-023, FP-025, FP-079 → MIGRATED; NF-12 Backend-Teil erledigt (UI offen).

**Abweichungen von der Planung:** Roadmap B6, S36-Punkte; Architektur §9.2, §10; `backend/AGENTS.md` §4.

**Offen / Übertrag:** TI-14 (Generierungsfortschritt per SSE) weiter offen; Slop-Pass für Ereignis-, NPC- und Intro-Prosa bei Bedarf.

**Commit-Vorschlag:** `feat(prose): S36 per-language lists (en/de), slop detection and capped rewrite, scene summaries and short descriptions as budgeted background jobs, prompt guidance`

**Nächste Session:** S38

---

### 2026-10-14 – S35: Präfixe, Zug-Sperren, Aktionsvorschläge, Fähigkeitsauswahl (B6 a, h)

**Erledigt**
- Präfixe `#` (Kommentar), `?` (Frage an den Erzähler), `!` (Kreativmodus, nur mit Spielleitermodus) im Zug.
- Zug-Sperren: offene Fähigkeitswahl oder Quest-Angebote → 409 `pending_choice` für Züge und Bewegung.
- `app/domain/characters/abilities.py`, Commands `SetAbilityOptions`, `ChooseAbilities`, `GrantAbilities`, `IncreaseSkill`; Startfähigkeiten im Plan des neuen Spiels; Optionen per KI mit Reparatur-Retry.
- Aktionsvorschläge (genau drei). Prompts `question`, `ability_options`, `action_suggestions` mit Snapshots.

**Tests**
- Backend: `uv run pytest -q` → 854 bestanden, 7 übersprungen (externe Smoke-Tests, Grund: ohne `RUN_EXTERNAL_AI_TESTS`); ruff, format, mypy (101 Dateien) grün.
- `tests/api/test_progression_api.py` (16): ALT-1, ALT-2, PROG-2 bis PROG-8, Sperren, Vorschläge.

**Paritätsstatus geändert:** FP-006, FP-007, FP-009, FP-015, FP-020, FP-034 → MIGRATED.

**Abweichungen von der Planung:** Roadmap B6, S35-Punkte; Architektur §9.2.

**Offen / Übertrag:** Spielleitermodus schaltbar und Levelaufstieg per Spielleiter (B7, PROG-1); NPC-Level-ups (PROG-9) mit S41; UI (S37).

**Commit-Vorschlag:** `feat(play): S35 prefixes, pending-choice gates, action suggestions, ability selection per level`

**Nächste Session:** S36

---

### 2026-10-14 – S34: Quests vollständig, Quest-Checks, Housekeeping, Tracker (B6 f)

**Erledigt**
- Quest-Angebote (`GameState.quest_offers`), annehmen/ablehnen; Belohnungen im Angebot (Währung, XP, Items, Ruf, Dispositionen mit Legacy-Intensitätsformel und erstem Eindruck), vergeben genau einmal beim Abschluss (`ClaimQuestReward`); Pause, Aufgeben, Ziel per Hand.
- Tracker als Vorschlag `tracker` und per API, typisiert pro Art, Countdown mit Fälligkeit, höchstens 15.
- `app/application/upkeep.py`: Quest-Check alle 5 und Housekeeping alle 4 Züge mit je einem Aufruf aus dem Zugbudget; Ergebnisse als gewöhnliche Vorschläge.
- Prompts `quest_check.j2`, `housekeeping.j2` mit Snapshots; API: Angebote, Ziel abschließen, Pause, Aufgeben, Tracker.

**Tests**
- Backend: `uv run pytest -q` → 835 bestanden, 7 übersprungen (externe Smoke-Tests, Grund: ohne `RUN_EXTERNAL_AI_TESTS`); ruff, format, mypy (100 Dateien) grün.
- `tests/integration/test_quests.py` (17), Vorschläge `quest_received`/`tracker` je vier Fälle, API-Fluss mit Annahme in `tests/api/test_turns.py`.

**Paritätsstatus geändert:** FP-014, FP-053, FP-090, FP-091 → MIGRATED; BUG-13 Regressionstest.

**Abweichungen von der Planung:** Roadmap B6, S34-Punkte; Architektur §9.2.

**Hinweis:** Bei der Fehlersuche habe ich `git checkout` auf `tests/integration/test_play.py` ausgeführt und dabei eine eigene, nicht committete S27-Zeile verworfen; sie ist wiederhergestellt (Diff geprüft). Fremde Änderungen waren nicht betroffen.

**Offen / Übertrag:** Quest-UI vollständig (S37).

**Commit-Vorschlag:** `feat(story): S34 quest offers with exactly-once rewards, quest checks, housekeeping, typed trackers`

**Nächste Session:** S35

---

### 2026-10-14 – S32: Item-Module, Implantate, Zauber mit Mana (B6 j)

**Erledigt**
- Commands `InstallModule`, `RemoveModule`, `InstallImplant`, `RemoveImplant`, `SpendNeed`, `LearnSpell`; `holder_of` liegt jetzt in `commands.py` (eine Quelle).
- Module: alle Ablehnungsregeln aus `modules.md`, Vereinzeln gestapelter Teile, Modul wandert zum Halter des Basis-Items, Gesundheitsverhältnis bleibt, Module reisen beim Übergeben mit, Ausrüster-Effekte zählen, Ziel-Effekte von Waffe und Modulen bei Treffern.
- Implantate: Slot, Duplikat, Kapazität (`CampaignRules.implant_capacity`), Bereinigung beim Verlassen des Inventars.
- Zauber: `SpellRules`/`spell_cost` (Formelparser, 10/25/50 × Level), Lernen per Vorschlag, Wirken im Zug (`Intent.spell`, Manaabzug vor der Erzählung, ohne Mana scheitert die Aktion).
- Prompt-Kontext: Zauber mit Kosten, Implantate, eingesetzte Module (nicht als lose Items).
- API: Module ein-/ausbauen, Implantate ein-/ausbauen.

**Tests**
- Backend: `uv run pytest -q` → 811 bestanden, 7 übersprungen (externe Smoke-Tests, Grund: ohne `RUN_EXTERNAL_AI_TESTS`); ruff, format, mypy (98 Dateien) grün.
- Tabellentests in `tests/integration/test_attachments.py` (19), API `tests/api/test_attachments_api.py`, je vier Fälle für die fünf neuen Vorschläge in `tests/unit/ai/test_proposals.py`.

**Paritätsstatus geändert:** FP-180, FP-181, FP-182 → MIGRATED.

**Abweichungen von der Planung:** Roadmap B6, S32-Punkte; Architektur §9.2.

**Offen / Übertrag:** Werkbank-, Implantat- und Zauber-UI (S33).

**Commit-Vorschlag:** `feat(items): S32 item modules, implants with slot capacity, spells with mana cost formula`

**Nächste Session:** S34

---

### 2026-10-14 – S30: Handel und Feilschen (B6 e, Teil 2)

**Erledigt**
- `app/domain/items/barter.py`: Sitzung, Abrechnung (`settle`), Feilsch-Wurf, tägliche Bestandsauffrischung mit Kampagnen-RNG.
- `GameState.barter_sessions`, Actor-Felder `trade_refused_until`, `barter_stock_updated`, Halter `trade` (Handelsbestand); Commands `SetBarterSession`, `EndBarterSession`, `SetTradeState`.
- `app/application/barter_service.py`: Start (Preise, ggf. neuer Bestand und Händlergeld), Feilschen, Abschluss, Beenden; Prompt `barter_prices.j2` mit Snapshot.
- API: `POST …/npcs/{aid}/trade`, `GET …/trade/{sid}`, `POST …/trade/{sid}/haggle|commit|conclude`.

**Tests**
- Backend: `uv run pytest -q` → 770 bestanden, 7 übersprungen (externe Smoke-Tests, Grund: ohne `RUN_EXTERNAL_AI_TESTS`); ruff, format, mypy (98 Dateien) grün.
- `tests/integration/test_barter.py` (14), API `test_trade_endpoints_and_a_session_in_a_fresh_app`.

**Paritätsstatus geändert:** FP-084 → MIGRATED; BUG-12 behoben.

**Abweichungen von der Planung:** Roadmap B6, S30-Punkt.

**Offen / Übertrag:** Abschluss-NPC-Zug nach dem Handel entfällt (kann mit S41 als Offscreen-Reaktion kommen).

**Commit-Vorschlag:** `feat(barter): S30 persisted barter sessions, haggling with seeded rolls, atomic settlement, daily stock refresh`

**Nächste Session:** S32

---

### 2026-10-13 – S29: Behälter, Stapel, Crafting (B6 e, Teil 1)

**Erledigt**
- `app/domain/items/handling.py`: Halter, Reichweite, nutzbare Dinge (nicht ausgerüstet, leer, ohne Module); `proposals.py` nutzt dieselben Funktionen.
- Commands `SplitStack`, `MergeStacks`; ein Bewegungsweg für geben, ablegen, aufnehmen, ein- und auslagern.
- `app/application/crafting_service.py`: Crafting in vier Modi mit zwei Aufrufen (Plausibilität/Probe, Ergebnis für den Grad mit Prosa), Behälter öffnen mit Probe und Inhalten aus Seeds.
- Prompts `craft_check`, `craft_result`, `container_contents`, `open_container` mit Snapshots; API `POST …/craft`, `GET …/things/{id}`, `POST …/things/{id}/open|move|split`, `POST …/things/merge`.

**Tests**
- Backend: `uv run pytest -q` → 754 bestanden, 7 übersprungen (externe Smoke-Tests, Grund: ohne `RUN_EXTERNAL_AI_TESTS`); ruff, format, mypy (95 Dateien) grün.
- Crafting-Tests pro Modus und Ablehnungen, Behälter, Stapel und Property-Test in `tests/integration/test_crafting.py`; API in `tests/api/test_social_api.py`.

**Paritätsstatus geändert:** FP-081, FP-082, FP-083 → MIGRATED.

**Abweichungen von der Planung:** Roadmap B6, S29-Punkte; Architektur §9.2.

**Offen / Übertrag:** Dinge teleportieren (Spielleitung, B7); Item in Währung (FP-086, B7).

**Commit-Vorschlag:** `feat(items): S29 stacks, containers with seeded contents, crafting in four modes`

**Nächste Session:** S30

---

### 2026-10-13 – S27: Party, Dispositionen, Beziehungen, Fraktionen, Aliase, Erinnerungen (B6 c)

**Erledigt**
- `app/domain/characters/dispositions.py`: Schritt, Bereich, erster Eindruck ×3, Schwellen-Labels, Feindseligkeit aus Dispositionen (auch für Kampf und NPC-Züge), `hostile_to_friendly`.
- Neue Vorschläge `disposition`, `hostile_to_friendly`, `relationship`, `faction_reputation` (nur mit Zeugen), `party`; Commands dazu sowie `AddFaction`, `UpdateFaction`, `RemoveFaction`, `AddMemory`.
- Neues Spiel: neue Fraktionen und Startwerte des Spielers im Startplan (geprüft gegen −80..20).
- Aliase für generierte NPCs; eindeutige Namensauflösung (`actors_named`) für Begleiter und vergleichende Proben.
- `app/application/memories.py`: Erinnerungen und Dispositionsänderungen beim Verlassen eines Orts (`/move`) und im Party-Intervall (Zug).
- Prompt-Kontext: Gefühle gegenüber dem Spieler, Beziehungen, Erinnerungen, Fraktionsruf mit Rufstufe, Aliase; Extraktion kennt die Dispositionsachsen.
- API: Party, Fraktionen (CRUD), Fraktionsruf des Spielers.

**Tests**
- Backend: `uv run pytest -q` → 724 bestanden, 7 übersprungen (externe Smoke-Tests, Grund: ohne `RUN_EXTERNAL_AI_TESTS`); ruff, format, mypy (92 Dateien) grün.
- Szenarien REL-1 bis REL-6, REL-8 in `tests/integration/test_relationships.py`; API in `tests/api/test_social_api.py`; Vorschläge in `tests/unit/ai/test_proposals.py` (je vier Fälle).

**Paritätsstatus geändert:** FP-040, FP-041, FP-044, FP-045, FP-046, FP-054, FP-092 → MIGRATED.

**Abweichungen von der Planung:** Roadmap B6, S27-Punkte; Architektur §9.2.

**Offen / Übertrag:** FAST-4 mit der Schnellreise (S38); NPC-Ziele aus Erinnerungen (S41); Fraktionsembleme (FP-130).

**Commit-Vorschlag:** `feat(social): S27 dispositions, directed relationships, witnessed faction reputation, factions and party API, NPC aliases and memories`

**Nächste Session:** S29

---

### 2026-10-13 – S25: Kampf und NPC-Züge (B6 b)

**Erledigt**
- `app/domain/combat.py`: Angriffe zwischen Akteuren mit Kampagnen-RNG (Skill, Attribut, Waffe mit Seltenheit, Abwehrskills, Zähigkeit, Wirksamkeit), Flächenangriff mit einem gemeinsamen Wurf und Positionen (Legacy-Tabelle), Schaden als `ChangeHealth`; `can_act`, `hostile_here`.
- `Intent.attacks` (Spieler und sofort mithandelnde Begleiter), Ergebnisse in Erzählung und Extraktion (`attacks.j2`), SSE-Ereignis `attack`.
- `app/application/npc_turns.py`: Plan- und Prosa-Aufruf, Doppelte und Mitangreifer werden aussortiert, Grenzen freundlich/feindlich getrennt (BUG-14), Häufigkeit per RNG, Budget- und KI-Fehler überspringen die NPC-Züge.
- Kampfstatus `GameState.in_combat`, Vorschlag `combat`, automatisches Ende ohne kampffähige Feinde; Tod des Spielers per `condition`, danach 422 `player_dead`.
- `CampaignRules`: `combat`, `npc_turns`, `combat_npc_turns`. Prompts `npc_turns.j2`, `npc_narration.j2` mit Snapshots.

**Tests**
- Backend: `uv run pytest -q` → 687 bestanden, 7 übersprungen (externe Smoke-Tests, Grund: ohne `RUN_EXTERNAL_AI_TESTS`); ruff, format, mypy (90 Dateien) grün.
- Szenarien COMBAT-1/2/3 in `tests/api/test_combat_turns.py`; BUG-14 und Regeln in `tests/unit/rules/test_combat_actors.py`; Budget `test_npc_turns_never_exceed_the_turn_budget`.

**Paritätsstatus geändert:** FP-095, FP-096, FP-097 → MIGRATED; FP-037 ergänzt (Tod des Spielers); BUG-14 behoben.

**Abweichungen von der Planung:** Roadmap B6, S25-Punkte (Angriffe aus der Deutung, zwei Aufrufe für NPC-Züge, Kampfstatus pro Kampagne, Spielende, Abwehr-Standard `Dodge`); Architektur §9.2/§9.3.

**Offen / Übertrag:** Feindseligkeit aus Dispositionen (S27); Initiative und Runden bleiben NF-01.

**Commit-Vorschlag:** `feat(combat): S25 attacks from the intent with seeded rolls, area attacks, NPC turns with separate limits (BUG-14), combat state and game over`

**Nächste Session:** S27

---

### 2026-10-13 – S23: Geplante Ereignisse und Zufallsereignisse (B6 d, Teil 2)

**Erledigt**
- Vorschläge `schedule_event` (in Minuten oder als Spielzeit, nur explorierte Orte, höchstens 30 Tage voraus) und `description` (Ding oder Ort ändert sich sichtbar); Commands `AddScheduledEvent`, `SettleScheduledEvent`, `UpdateThing`, `UseRandomEventSeed`.
- `apply_changes`/`to_commands` mit Szenenort `at`: Ereignisse (und später Offscreen-NPCs, S41) laufen durch dieselbe Validierung wie Spieleraktionen, nur an einem anderen Ort.
- `app/application/world_events.py`: fällige Ereignisse in Fälligkeitsreihenfolge, ein Aufruf pro Ereignis (`EventResolution`), alles oder nichts pro Ereignis, Protokoll- und Prosa-Eintrag; Zufallsereignisse mit Seed-RNG (`app/domain/story/random_events.py`), ein Aufruf (`RandomEvent`). Verdrahtet im Zug (Phase `events`, Budget des Zuges) und bei `/move`.
- Generierung liefert Orts- und Regions-Seeds; Datei-Seeds als `defs/random_events.yaml`.
- Prompts `tasks/scheduled_event.j2`, `tasks/random_event.j2` mit Snapshots; Endpunkt `GET …/scheduled-events`.

**Tests**
- Backend: `uv run pytest -q` → 670 bestanden, 7 übersprungen (externe Smoke-Tests, Grund: ohne `RUN_EXTERNAL_AI_TESTS`); ruff, format, mypy (87 Dateien) grün.
- Szenarien: TIME-4, EVENT-3, EVENT-4 `test_time4_two_events_in_one_advance_resolve_in_due_order_and_never_replay`; EVENT-5 (angepasst) `test_event5_an_action_that_crosses_a_local_event_resolves_it_in_the_same_turn`; EVENT-6, EVENT-7, EVENT-8/TIME-7, EVENT-1, EVENT-2 in `tests/integration/test_events.py`; BUG-09; Budget `test_events_never_exceed_the_turn_budget`.

**Paritätsstatus geändert:** FP-018, FP-072 → MIGRATED; BUG-09 behoben.

**Abweichungen von der Planung:** Roadmap B6, S23-Punkte (keine Tool-Schleife, EVENT-5 als eigener Eintrag, Fehlversuche begrenzt, ein Aufruf pro Zufallsereignis); Architektur §9.2 und §9.3 (Phase `events`).

**Offen / Übertrag:** Ereignisse aus Spielleiter-Zeitsprüngen (`/time`, B7) nutzen denselben `WorldEvents.resolve_due`.

**Commit-Vorschlag:** `feat(world): S23 scheduled and random events through validated proposals at the event location`

**Nächste Session:** S25

---

### 2026-10-13 – S22: Kalender, Tagesabschnitte, Wetter (B6 d, Teil 1)

**Erledigt**
- `app/domain/world/weather.py`: Wetter pro Region und Jahreszeit, gewichtet nach Häufigkeit, Dauer aus dem Bereich des Typs, Kampagnen-RNG; Region ohne eigenes Wetter erbt von der Elternregion; Exposition pro Ort (`exposed`/`sheltered`/`none`). Gewürfelt wird in `AdvanceTime` und beim Anlegen einer Region, nie beim Lesen.
- `Calendar.segments` (Tagesabschnitte pro Kalender, Standard = Legacy-Grenzen).
- Regionsgenerierung liefert `weather` (Jahreszeiten per Name, geprüft gegen den Kalender, Reparatur-Retry bei unbekannter Jahreszeit oder `min > max`).
- Szene (`weather`) und Prompt (`<weather>` im `<time>`-Block) zeigen das lokale Wetter.
- Endpunkte: `GET …/calendar`, `GET /world-profiles/calendar/default`, `POST /world-profiles/calendar/generate` (KI, Prompt `tasks/generate_calendar.j2` aus `calendar-generator.xml.njk`).

**Tests**
- Backend: `uv run pytest -q` → 643 bestanden, 7 übersprungen (externe Smoke-Tests, Grund: ohne `RUN_EXTERNAL_AI_TESTS`); ruff, format, mypy (84 Dateien) grün.
- Szenarien: TIME-1 (auf die Zeitmechanik reduziert) `test_time1_eight_hours_of_sleep_in_one_step`, TIME-3 `test_time3_crossing_into_spring_recomputes_the_weather_exactly_once`; TIME-2 seit B5.

**Paritätsstatus geändert:** FP-070, FP-071 → MIGRATED.

**Abweichungen von der Planung:** Roadmap B6 „Abweichungen (B6)“, S22-Punkte; Architektur §9.2 „Umsetzung B6“.

**Offen / Übertrag:** Kalender einer laufenden Kampagne ersetzen (B7); Jahreszeiten-Bildtexte (FP-130); TIME-4/TIME-7 → S23, TIME-5 → S44, TIME-6 → S38/S42.

**Commit-Vorschlag:** `feat(world): S22 calendar segments, regional weather with seeded rolls and inheritance, calendar endpoints`

**Nächste Session:** S23

---

### 2026-10-13 – B5-Restarbeiten und Abschlussbericht

**Erledigt**
- Alle B5-Überträge aus früheren Sessions umgesetzt:
  - Modifikatoren aus Ausrüstung, Modulen, Implantaten und Ortseffekten in Proben, maximaler Gesundheit, Heilung und Zeit-Ticks (`domain/modifiers.py`);
  - neue Skills nur per Vorschlag (FP-032);
  - XP für besiegte Gegner einmal skaliert (BUG-03, FP-035).
- Neue Vorschläge:
  - `item_used`: Item-Wirkung, wird beim erneuten Benutzen aufgefrischt;
  - `condition`: Tod oder Kampfunfähigkeit, Leichen-Countdown pro Zug (FP-037).
- FP-069: Tagesabschnitt, Datum, Feiertag und Licht (`domain/world/clock.py`), TIME-2 nachgebaut; Uhr in Szene und Prompt.
- FP-039: Schwellen-Sätze der Bedürfnisse im Prompt, NEED-1–6 und NEED-8 nachgebaut.
- FP-043: NPCs tragen generierte Ausrüstung (automatisch angelegt); `POST …/player/equip|unequip`.
- REG-3 vollständig: Die Deutung erkennt Reiseziel und Begleiter, der Zug liefert `travel`, `/move` nimmt `companion_ids`.
- Gateway:
  - Usage im Stream (`stream_options.include_usage`);
  - `AI_MAX_TOKENS` (16 000) und `AI_GENERATION_TIMEOUT_SECONDS` (600);
  - LiteLLM lädt keine `.env` mehr (`LITELLM_MODE=PRODUCTION`).
- Fehler behoben: Zustand und Commands teilten Objekte; `apply` kopiert jetzt jedes Command.
- B5-Smoke `tests/smoke/test_external_play.py` mit Freigabe, 4 Läufe: Lauf 1 rot (Token-Limit), Läufe 2 und 3 rot (Abbruch nach 5 min, doppelte Retries), Lauf 4 **grün** nach den Fixes. Details im Bericht §6.
- Gateway-Fixes aus den Smoke-Läufen: nur noch Router-Retries (`max_retries: 0`, `allowed_openai_params`; vorher 9 statt 3 Anfragen bei `nvidia_nim`); Generierungsaufrufe gestreamt (`TextRequest.stream`).
- Abschlussbericht [reports/2026-10-13-B5-kernschleife-api.md](reports/2026-10-13-B5-kernschleife-api.md).

**Tests**
- Backend: `uv run pytest -q` → 630 bestanden, 7 übersprungen (externe Smoke-Tests, Grund: ohne `RUN_EXTERNAL_AI_TESTS`); ruff, format, mypy grün; Docker-Image baut, Container-Prüfung grün.
- Extern: `RUN_EXTERNAL_AI_TESTS=1 uv run pytest tests/smoke/test_external_play.py -m external_ai` → 1 bestanden (Lauf 4, 39 min: neues Spiel 1 550 s, Zug 305 s mit 3 Aufrufen, Bewegung 492 s).

**Paritätsstatus geändert:** FP-030, FP-032, FP-039, FP-043, FP-069 → MIGRATED; FP-035, FP-037, FP-064 Nachweise ergänzt.

**Abweichungen von der Planung:** Roadmap B5 „Abweichungen (S11–S14)“ ergänzt (Tod, XP, Item-Wirkung, Skills, Ausrüstung, Modifikatoren, Tagesabschnitte, FP-005 nach B7, `.env`-Fund, Token- und Zeitgrenzen).

**Offen / Übertrag:** siehe „Offene Überträge“.

**Commit:** `feat: B5 core loop and API v1 – validated AI proposals, world generation with start profiles, campaigns/new game/movement, turn pipeline with SSE and idempotency`

**Nächste Session:** S15 (F0) oder B6, nach Entscheidung zum Tempo

---

### 2026-10-12 – S14: Zug-Pipeline, SSE, Idempotenz (B5 – Phase abgeschlossen, Meilenstein)

**Erledigt**
- `application/turn_service.py`: Lock pro Kampagne (409), `client_turn_id` idempotent (anderer Text → 409), Zug als Hintergrundaufgabe. Ablauf: Deuten (`Intent`) → Probe mit Kampagnen-RNG → Erzählung gestreamt → `ChangeList` extrahieren → `apply_changes` → Verlauf → Autosave-Snapshot → atomares Speichern mit Versionsprüfung und `last_turn`.
- Zugprotokoll `turns/<id>.json`: Intent, Wurf, Grad, Erzählung, angewandte/verworfene Änderungen, Hinweise, KI-Aufrufe (Zweck, Provider, Modell, Latenz, Versuche), Fehler. Ein beim Neustart noch laufender Zug liest sich als `interrupted`.
- SSE `GET …/turns/{tid}/events` (`status`, `roll`, `narration_delta`, `turn_completed`/`turn_failed`, Heartbeat 15 s, Replay), Origin-Prüfung auch für den Stream. `AICancelled` beim Abbruch der Aufgabe.
- Gateway in der App verdrahtet (Konstruktion aus `Settings`, lazy; ungültig/leer → 503 `ai_unavailable`), `Budget.end_turn` nach jedem Zug.
- `ai/context.py` + `game_state.j2`: Prompt-Kontext aus `GameState` mit IDs; Extraktions-Prompt auf `ChangeList` umgestellt; Snapshots für alle neuen Templates.
- OpenAPI vollständig beschrieben, Export `backend/openapi.json` mit Drift-Test; README-Abschnitt „Spielen über die API“, mit genau diesen curl-Befehlen gegen einen Server mit Fake-KI geprüft.
- Demo-Kampagne `tests/demo.py` (NF-13).

**Tests**
- Backend: `uv run pytest` → 575 bestanden, 6 übersprungen (externe Smoke-Tests, Grund: ohne `RUN_EXTERNAL_AI_TESTS`); ruff, format, mypy grün.
- Akzeptanz: Spielfluss neues Spiel → 3 Züge (Probe, abgelehnt) → Bewegung zu Stub → Neuladen in frischer App → weiterer Zug `tests/integration/test_play.py::test_new_game_turns_move_reload_and_play_on`; ≤ 3 Aufrufe aus dem Zugprotokoll `test_a_normal_turn_needs_at_most_three_ai_calls`; doppelte `client_turn_id` `test_the_same_client_turn_id_plays_only_once`; Stream-Abbruch `test_a_broken_stream_fails_the_turn_and_changes_nothing`; ALT-8 `test_alt8_a_rejected_action_changes_nothing_but_the_record`; ALT-9 `test_alt9_an_impossible_checked_action_fails_without_its_mutation`; Budget `test_the_call_budget_per_turn_stops_a_turn_before_the_commit`; OpenAPI `tests/api/test_openapi.py`.

**Paritätsstatus geändert:** FP-001, FP-002, FP-012, FP-013, FP-016 (Backend), FP-101, TI-04, TI-11 → MIGRATED. FP-090 Basis (bleibt PLANNED), TI-07 Basis (TS-Typen in F0).

**Abweichungen von der Planung:** Roadmap B5 „Abweichungen (S11–S14)“, Architektur §5 und §9.2.

**Offen / Übertrag:** siehe „Offene Überträge“. Kein Zug gegen einen echten Provider (Freigabe nötig).

**Commit-Vorschlag:** ein Commit für Phase B5: `feat: B5 core loop and API v1 – commands and validated AI proposals, world generation with start profiles, campaigns/new game/movement, turn pipeline with SSE and idempotency`

**Nächste Session:** S15 (F0)

---

### 2026-10-12 – S13: Kampagnen-API, neues Spiel, Bewegung, Intro (B5, Teil 3)

**Erledigt**
- `application/campaign_service.py`: `POST /campaigns` = neues Spiel (Charakter validiert über die Punktepools, Kampagnensprache, Startregion, Start-Ort, Intro; gespeichert erst nach Erfolg), Liste, Abruf, Umbenennen, Löschen in den Papierkorb, Snapshots und Wiederherstellen, Szene, Orte, Regionen, Quests, Verlauf.
- Bewegung `POST …/move` über `exit_id`: nur Ausgänge des aktuellen Orts (sonst 422 ohne Mutation), Stub-Expansion, Begleiter reisen mit, Zeit + Reisezeit, `visited`, Verlaufseintrag `move` ohne Text.
- Ausgänge manuell anlegen/löschen (paarweise), neue Commands `VisitLocation`, `AddHistory`, `RemoveExit`.
- `RuleViolation` → 422 `invalid_action`; `Problem`-Modell und dokumentierte Fehlerantworten.

**Tests**
- `tests/api/test_campaigns.py` (25): neues Spiel, Intro, Sprache, Punktverteilung, KI-Fehler ohne Teilkampagne, CRUD, Snapshots, REG-1 bis REG-6, Lock, Ausgänge, Weltprofile.

**Paritätsstatus geändert:** FP-027, FP-047, FP-063, FP-064 → MIGRATED. NF-12 (Sprachfeld) und NF-06 (API): Basis, bleiben PLANNED wegen UI.

**Abweichungen:** neues Spiel ohne `/new-game` und `draft`; Bewegung nur per `/move` (REG-3/REG-4 entsprechend nachgebaut); Lock → 409. Details: Roadmap B5.

**Nächste Session:** S14

---

### 2026-10-12 – S12: Generierung und Startinhalte (B5, Teil 2)

**Erledigt**
- `application/generation_service.py`: neues Spiel (`NewGamePlan`), Stub-Expansion in einem Aufruf (`LocationDetails`), Regionseingang → Region mit der ID des Region-Stubs (`RegionPlan`), Intro. Alles-oder-nichts über `proposals.apply_all`; bei Fehlern bleibt der Stub.
- `ai/schemas/generation.py`; Übersetzung in Commands in `ai/proposals.py` (neue Commands `UpdateLocation`, `AddRegion`, `AddRegionStub`, `RemoveRegionStub`), Rückkanten beim Expandieren.
- FP-089: `domain/naming.py` (englische Sperrlisten, Dedupe) über den neuen Inhalts-Check `StructuredRequest.check` → Reparatur-Retry.
- FP-080: Seltenheit per Kampagnen-RNG (`domain/items/rarity.py`); NPC-Attributstufen wie Legacy.
- NF-13: `domain/content/` mit zwei Weltprofilen (`frontier-fantasy`, `salvage-station`), gregorianischem Kalender und Charaktervorlage; FP-104: `SettingsRepository` und `/world-profiles`-CRUD.
- `domain/new_game.py`: Charaktererstellung und Zustandsgerüst.

**Tests**
- `tests/integration/test_generation.py` (10): deterministisch pro Seed, genau einmal expandiert, KI-Fehler lässt Stub, Regionseingang, Namen repariert, unbekanntes Ausgangsziel repariert.

**Paritätsstatus geändert:** FP-060, FP-061, FP-062, FP-076, FP-080, FP-089, FP-104, NF-13 → MIGRATED (Nachweise teils erst mit S13/S14 vollständig).

**Abweichungen:** ein Aufruf pro Stub-Expansion; `legacy/new-game-settings/` ist gitignored (F-03), nur Struktur übernommen; zwei statt drei Profile.

**Nächste Session:** S13

---

### 2026-10-12 – S11: Commands, ProposedChange, CampaignRules (B5, Teil 1)

**Erledigt**
- `domain/commands.py`: Command-Union für die P0-Änderungen mit `apply`; `domain/rules/campaign.py` `CampaignRules` (Grenzen für Zeit, Reisezeit, Statusdauer, Währung, Mengen, neue Entitäten pro Zug; XP und Umstände aus Charakter- und Probenregeln).
- `ai/schemas/changes.py`: 18 `ProposedChange`-Typen (Referenzen per ID, Mengen als Stufen) plus `TimePassed` aus der Deutung.
- `ai/proposals.py`: Referenz- und Grenzprüfung, Übersetzung, Anwendung pro Vorschlag auf einer Kopie, Invariantenprüfung, verworfene Vorschläge mit Code und Grund. Schadens- und Heilmengen wie Legacy (`_severityToDamage`, `_estimateHealingAmount`, JS-Rundung).

**Tests**
- `tests/unit/ai/test_proposals.py` (72): je Typ gültig, ungültige Referenz, Grenzverletzung, Typfehler/lokalisierte Werte; atomares Verwerfen; Entitätsgrenze; Stapelteilung.

**Paritätsstatus geändert:** TI-03, TI-15 → MIGRATED.

**Nächste Session:** S12

---

### 2026-10-12 – S10: Externer KI-Smoke-Test (B4 – Phase abgeschlossen)

**Erledigt**
- `backend/tests/smoke/test_external_ai.py` (Marker `external_ai`): Text, strukturiert ohne (10×) und mit (5×) `response_format`, Streaming, Kontext 8k/16k/32k mit Code-Wort (Abbruch beim ersten Fehler), ein Zug mit Sprache `de` (`Intent` über die echten Prompts, Minuten 9:00→12:00, danach deutsche Erzählung). Skip ohne `RUN_EXTERNAL_AI_TESTS=1` in der Prozessumgebung (nicht aus `.env`) oder ohne Provider; getestet wird der erste Eintrag in `AI_PROVIDERS`.
- OpenRouter `google/gemma-4-31b-it:free`: 17:00–17:29 UTC durchgehend 429 „rate-limited upstream“ (ca. 18 Anfragen, keine Tokens) → Stopp mit Empfehlung.
- Nutzerentscheidung: NVIDIA-Endpunkt. `.env` umgestellt (Sicherung `.env.bak-openrouter-2026-10-12`, gitignoriert): `nvidia-glm` (`nvidia_nim/z-ai/glm-5.3-flash`) zuerst, `nvidia-kimi` (`nvidia_nim/moonshotai/kimi-k3`) als Fallback. Kimi: 363 s für einen Einzeiler, zweite Probe rot → nicht weiter gemessen.
- GLM-Lauf: 6/6 grün, 25 Aufrufe, JSON-Treue 15/15 im ersten Versuch, Kontext bis 30k Tokens, deutsche Erzählung mit kanonischen Feldern; Latenz 22–78 s.
- `docs/ai-provider-notes.md` (ohne Secrets); A-04 bestätigt, §7.7, Roadmap B4 (Status, Abweichungen), README, FP-110-Notiz aktualisiert.
- Worktree: `.env` als Symlink auf die `.env` des Hauptcheckouts (gitignoriert).

**Tests**
- Extern: `RUN_EXTERNAL_AI_TESTS=1 uv run pytest -m external_ai` → 6 bestanden, 443 abgewählt (874 s).
- Offline: siehe Abschlussvalidierung im Bericht; Smoke-Tests dort übersprungen mit Grund.

**Paritätsstatus geändert:** keiner (FP-110 nur Notiz ergänzt).

**Abweichungen von der Planung:** Testmodell gewechselt (Nutzerentscheidung); `max_tokens` großzügig wegen Reasoning-Modell. Siehe Roadmap B4 „Abweichungen (S10)“.

**Offen / Übertrag (B5):** Usage im Stream fehlt (`stream_options.include_usage`); `max_tokens` großzügig; Latenz 1,5–2,5 min pro Zug (Streaming, Fortschritt, Timeouts); LiteLLM meldet keine Kosten für das Modell.

**Commit-Vorschlag:** `test(ai): B4 external smoke tests (opt-in) and provider notes – GLM-5.3-flash via NVIDIA confirmed`

Bericht: [reports/2026-10-12-B4-ki-smoke-test.md](reports/2026-10-12-B4-ki-smoke-test.md).

**Nächste Session:** S11 (B5)

---

### 2026-10-12 – S09: Strukturierte Ausgaben, Budget, Prompts (B3, Teil 2 – Phase abgeschlossen)

**Erledigt**
- `run_structured` (gemeinsam für `LiteLLMGateway` und `FakeGateway`): Schema im System-Prompt, `response_format` nur bei bestätigter Unterstützung, toleranter JSON-Extraktor (Prosa, Code-Fences), strikte Validierung, ein Reparatur-Retry mit Fehlerliste (Feldpfade, nie die Eingabe), danach `AIInvalidOutput` bzw. `AIEmptyResponse`.
- `app/ai/budget.py`: Aufrufe pro Zug (inkl. Reparatur-Retries), Hintergrund-Lane abschaltbar und nur ohne laufenden Vordergrundaufruf; `AIBudgetExceeded` (429 `budget_exceeded`).
- Aufrufprotokoll `ai_call` (Zweck, Zug, Provider, Modell, Tokens, Kosten, Latenz, Versuche, Ergebnis), Volltext nur mit Debug-Verzeichnis (JSONL pro UTC-Tag, redigiert).
- Fähigkeitsprüfung einmal pro Provider beim ersten Aufruf im Thread; nicht unterstützte `extra`-Optionen werden protokolliert (FP-119). Befund: Für `ollama/…` fragt LiteLLM dabei den Modellserver; im Konstruktor hätte das die Suite ins Netz geführt – die Netzwerksperre aus S08 hat es erkannt.
- Prompts `app/ai/prompts/`: `system.j2`, `base_context.j2`, `tasks/intent.j2`, `tasks/narration.j2`, `tasks/extract_changes.j2` (aus `base-context.xml.njk`, `plausibility-check.njk`, `player-action.njk`, `events-xml.njk`), Sprachanweisung per BCP-47; Snapshot-Tests.
- Erstes KI-Schema `app/ai/schemas/intent.py` (`Intent`, `SkillCheck`, `OpposedCheck`, `CircumstanceModifier`) mit Domänen-`Difficulty` und `Minutes`.

**Tests**
- Backend: ruff, format, mypy (strict, 62 Dateien) grün; `uv run pytest -q` → 443 bestanden, 0 übersprungen.
- Akzeptanzkriterien B3 mit Nachweis: Timeout `test_timeout_is_retried_then_raises_ai_timeout`; 429 `test_rate_limit_carries_retry_after`; 5xx `test_server_error_is_retried_a_bounded_number_of_times`; Verbindung `test_connection_error_raises_ai_unavailable`; Modell `test_unknown_model_raises_model_not_found`; leer `test_empty_answer_raises_empty_response` und `[empty]`; kein JSON `[no-json]`; Schemafehler `[schema-error]` (`test_after_the_repair_attempt_a_controlled_error_is_raised`); Stream-Abbruch `test_stream_abort_raises_ai_unavailable`; Fallback `test_fallback_to_second_provider`; Budget `test_calls_per_turn_are_capped_and_reset_per_turn`, `test_gateway_enforces_the_budget_before_calling`; Kanarien-Key `test_canary_key_is_not_in_errors_or_logs`, `test_ai_health_lists_names_models_and_routes_but_no_secrets`; selbstgehostet `test_self_hosted_providers_without_key_are_parsed`; Sprachneutralität `test_intent_rejects_localized_values`, `test_date_text_is_rejected_through_the_repair_path`; Prompt-Snapshots `test_prompt_matches_snapshot`; kein Netz `test_the_suite_notices_network_access_even_when_it_is_swallowed`.

**Paritätsstatus geändert:** FP-112, FP-113, FP-115, FP-116, FP-117, FP-119, FP-125, TI-09, TI-10 → MIGRATED. TI-15: weitere Basis, bleibt PLANNED (Test pro `ProposedChange`-Schema in S11). TI-05 bleibt PLANNED (UI, Spielstände).

**Abweichungen von der Planung:** Roadmap B3 „Abweichungen (S09)“, Architektur §7.5 und §7.7 (gemeinsame `run_structured`, Fähigkeitsprüfung beim ersten Aufruf, Budget zählt Reparatur-Retries, `game_state` vorgerendert bis B5, erstes Schema `Intent`, kein Recorder).

**Offen / Übertrag:** siehe „Offene Überträge“ oben (B4, B5). Nachträglich geprüft: `docker build` mit litellm/jinja2 grün, im Container `/api/v1/health` und `/api/v1/ai/health` → 200. Bericht: [reports/2026-10-12-B3-ki-gateway.md](reports/2026-10-12-B3-ki-gateway.md). Hinweis für B4: Der Worktree hat keine `.env`; die Smoke-Tests brauchen die `.env` des Hauptcheckouts.

**Commit-Vorschlag:** ein Commit für Phase B3: `feat(ai): B3 AI gateway – LiteLLM providers and routes, error hierarchy, fallback, budget, structured output with repair retry, Jinja2 prompts, fake gateway, /ai/health`

**Nächste Session:** S10 (B4, eigene Freigabe nötig)

---

### 2026-10-12 – S08: KI-Gateway (B3, Teil 1)

**Erledigt**
- Abhängigkeiten `litellm==1.105.0` und `jinja2==3.1.6` (exakt gepinnt, Architektur §4).
- `app/ai/providers.py`: eindeutige Namen, `AI_ROUTES` gegen die Provider geprüft, `fallback_chain` (gerouteter Provider zuerst, `null` deaktiviert), neue Felder `system_prompt_append`/`prefill`.
- `app/ai/gateway.py`: `TextRequest`/`TextResult`/`TextDelta`, `AIError`-Hierarchie (als `AppError`), `AIGateway`-Protokoll, `LiteLLMGateway` mit `complete_text` und `stream_text` (Router-Retries, eigener Fallback, Semaphor pro Provider, Timeout zwischen Chunks, Usage und Kosten, Prefill).
- `app/ai/fake.py`: `FakeGateway` mit Skript pro Zweck, Skriptdatei und `assert_consumed`.
- `GET /api/v1/ai/health` (`app/api/v1/ai.py`, `application/health.ai_health`): Namen, Modelle, Routen, Feldpfade; keine Keys, kein `api_base`, kein Aufruf.
- Sicherheitsfunde behoben: LiteLLM schrieb eigene Klartext-Logs an der Redaktion vorbei (jetzt über den JSON-Handler, ab WARNING); LiteLLM las ohne Key Provider-Keys aus `os.environ` (jetzt Platzhalter `"none"`); `supports_response_schema` für `ollama/…` öffnet eine Netzverbindung (wird in S09 berücksichtigt).
- `tests/conftest.py`: Netzwerksperre blockiert auch DNS und lässt den Test beim Teardown scheitern, wenn ein Versuch stattfand (Gegenprobe `test_the_suite_notices_network_access_even_when_it_is_swallowed`).

**Tests**
- Backend: ruff, format, mypy (strict, 58 Dateien) grün; `uv run pytest -q` → 402 bestanden, 0 übersprungen.
- Fehlerpfade gegen gemockten HTTP-Transport (echter LiteLLM-Code): Timeout, 429 mit `Retry-After`, 5xx mit begrenzter Versuchszahl, Verbindungsfehler, Modell nicht gefunden, leere Antwort, Stream-Abbruch, Stream-Stillstand, Fallback (Text und Stream), Kanarien-Key.

**Paritätsstatus geändert:** FP-110, FP-111, FP-114 → MIGRATED. FP-112, FP-113, FP-117, FP-119, TI-05: Basis, bleiben PLANNED.

**Abweichungen von der Planung:** siehe Roadmap B3 „Abweichungen (S08)“ und Architektur §7.1–§7.3 (eigener Fallback statt Router-Fallbacks, Cooldowns aus, zusätzliche Provider-Felder, `AIError` als `AppError`, `AICancelled` erst in B5, Gateway noch nicht in der App verdrahtet).

**Offen / Übertrag:** B5: Gateway in der App verdrahten (`AI_PROVIDERS` ungültig → 503 `ai_unavailable`), `AICancelled` beim SSE-Abbruch.

**Commit-Vorschlag:** ein Commit für Phase B3 nach S09.

**Nächste Session:** S09

---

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
