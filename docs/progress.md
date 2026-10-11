# Fortschritt

> Übergabeprotokoll zwischen den Sitzungen. Neueste Einträge stehen **oben**. Jede Session hängt am Ende genau einen Eintrag an (Format unten).
> Reihenfolge und Inhalt der Sessions: [roadmap/sessions.md](roadmap/sessions.md).

## Aktueller Stand

| | |
|---|---|
| Letzte abgeschlossene Session | **S01** – Backend-Gerüst (B0), 2026-10-11 |
| Nächste Session | **S02** (siehe `roadmap/sessions.md`) |
| Tests | Backend: 15 bestanden, 0 übersprungen; ruff, format und mypy grün. Legacy: 2235 von 2290 grün (Referenzlauf vom 2026-10-11) |
| Offene Überträge | B4: Secrets aus `.env` in die Log-Redaktion aufnehmen; Skip-Logik für `external_ai`. B5: Origin-Prüfung für SSE. |

## Einträge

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
