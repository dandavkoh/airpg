# Abschlussbericht S01 – Backend-Gerüst (Phase B0)

> Datum: 2026-10-11 · Phase: B0 · Session: S01 · Status: **abgeschlossen**
> Übergabe für die nächste Sitzung: [progress.md](../progress.md). Roadmap: [backend.md B0](../roadmap/backend.md).

## 1. Ergebnis

Das Backend-Gerüst ist lauffähig: Konfiguration aus der Umgebung, einheitliches Fehlerformat (Problem Details), JSON-Logging mit Secret-Redaktion, Health-Endpunkt, Offline-Testgerüst, Lint und Typprüfung sowie ein minimales Dockerfile. Spiellogik gibt es noch keine.

## 2. Freigabe

In `AGENTS.md` stand die Planung noch als „wartet auf Freigabe“. Der Start von S01 durch den Nutzer wurde als Freigabe gewertet und in `AGENTS.md` eingetragen. Falls das nicht gemeint war, wird der Eintrag zurückgenommen.

## 3. Umgesetzt

| Datei | Inhalt |
|---|---|
| `backend/pyproject.toml`, `uv.lock`, `.python-version` | uv-Projekt, Python 3.12.13. Laufzeit: fastapi, pydantic, pydantic-settings, uvicorn. Dev: pytest, httpx, ruff, mypy. |
| `app/core/settings.py` | Alle Variablen aus `.env.example`. Ungültige Werte brechen den Start mit Feldnamen ab. Ein kaputtes `AI_PROVIDERS` bricht den Start nicht ab. Liest `../.env` (Projektroot) und `.env`; beide sind optional. |
| `app/core/errors.py` | `ErrorCode`, `AppError` und Handler im Problem-Details-Format: 404/405, 422 ohne Eingabe-Echo, 500 ohne Interna. |
| `app/core/logging.py` | JSON auf stdout mit `request_id`. Redaktion von Env-Werten (`*_KEY`, `*_TOKEN`, `*_SECRET`), `Authorization` und `sk-…`-Keys. Auch uvicorn loggt als JSON. |
| `app/main.py` | App-Factory. Middleware für Request-ID (`X-Request-ID`) und Request-Log (nur Pfad, keine Query). Origin-Prüfung für nicht-sichere Methoden (403 `origin_not_allowed`). |
| `app/application/health.py`, `app/api/v1/health.py` | `GET /api/v1/health` liefert `{status, version, data_dir_writable, ai}`. |
| `app/ai/providers.py` | `ProviderConfig` und Status `unconfigured` / `configured` / `misconfigured`. Bei Fehlern werden nur Feldpfade geloggt, keine Werte. |
| `backend/Dockerfile`, `.dockerignore` | python:3.12-slim, uv 0.10.10, Nicht-root-User, `DATA_DIR=/data`. |
| `tests/` | Netzwerk ist per Fixture blockiert, die Marker `feature` und `external_ai` sind registriert, `--strict-markers` ist aktiv. |

## 4. Nachweise

| Kriterium | Nachweis | Ergebnis |
|---|---|---|
| `uv run uvicorn app.main:app` startet | manueller Start ohne `.env` | ✅ |
| `/api/v1/health` liefert 200 | `curl`: `{"status":"ok","version":"0.1.0","data_dir_writable":true,"ai":"unconfigured"}` | ✅ |
| `/api/v1/openapi.json` ist erreichbar | `curl` → 200; `test_openapi_is_served` | ✅ |
| Start ohne `.env` (`ai: "unconfigured"`) | `test_health_without_ai_config`, manueller Start | ✅ |
| Echte `.env` wird korrekt gelesen | Settings gegen die `.env` im Hauptcheckout geprüft, inklusive Inline-Kommentaren (`ai: configured`); nur nicht-geheime Felder ausgegeben | ✅ |
| 404/422 als Problem Details mit `code` und `request_id` | `test_404_is_problem_details`, `test_422_is_problem_details_without_input_echo` | ✅ |
| 500 ohne Interna | `test_500_is_problem_details_without_internals` | ✅ |
| Kanarien-Key erscheint nicht im Log (auch nicht in Antworten) | `test_canary_key_never_appears_in_logs_or_responses` | ✅ |
| `app.domain` importiert weder fastapi, litellm noch os/time/random | `test_domain_does_not_import_io_or_frameworks` (AST-basiert) | ✅ |
| Settings-Validierung | `test_settings_*` (5 Fälle) | ✅ |
| Origin-Prüfung (TI-06) | `test_mutation_from_foreign_origin_is_rejected` | ✅ |
| `docker build backend` | Build erfolgreich; `/health` im Container liefert 200; Prozess läuft als uid 10001 | ✅ |

## 5. Validierung

```bash
cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy app && uv run pytest -q
```

| Suite | Ergebnis |
|---|---|
| ruff check | grün |
| ruff format --check | grün (18 Dateien) |
| mypy (strict) | grün (14 Dateien) |
| pytest | **15 bestanden**, 0 übersprungen, 0 Warnungen |
| Frontend | noch nicht vorhanden (F0) |

## 6. Paritätsstatus

Kein Eintrag steht auf `MIGRATED`. Die TI-Tabelle in `feature-parity.md` hat jetzt eine Spalte „Migration“. TI-01, TI-06 und TI-13 bleiben `PLANNED`, weil sie über weitere Phasen laufen. Ihre Basis aus S01 ist dort mit Testreferenzen vermerkt.

## 7. Abweichungen von der Planung

Alle Abweichungen sind dokumentiert in `roadmap/backend.md` (B0), in der Architektur §4 und §9.1 sowie in `backend/AGENTS.md`.

1. **`uvicorn` als Laufzeitabhängigkeit:** stand nicht in der Liste des Prompts, ist für `uv run uvicorn` aber zwingend.
2. **`anyio`-Plugin statt `pytest-asyncio`:** Async-API-Tests über `httpx.ASGITransport`. Starlettes `TestClient` ist mit httpx als veraltet markiert. Keine neue Abhängigkeit.
3. **`mypy --strict` für das ganze Paket**, nicht nur für `domain/`.
4. **`app/ai/providers.py` schon in B0**, nur Konfigurationsmodell und Status. Grund: `/health` muss `misconfigured` erkennen.
5. **Neue Fehlercodes:** `method_not_allowed`, `origin_not_allowed`, `http_error`.

## 8. Offene Punkte und Überträge

| Phase | Punkt |
|---|---|
| B4 | Die Log-Redaktion kennt Keys nur aus `os.environ`. pydantic-settings lädt `.env`, ohne `os.environ` zu setzen. Ein Key, der nur in `.env` steht, wird bis dahin nur über das `sk-`-Muster erkannt. Die Auflösung von `api_key_env` muss die Werte an die Redaktion melden. |
| B4 | Skip-Logik für `external_ai` ohne `RUN_EXTERNAL_AI_TESTS=1`; eindeutige Provider-Namen prüfen. |
| B5 | Origin-Prüfung auch für SSE-GETs. |
| I1 | Compose mit Healthcheck, Port-Bind `127.0.0.1` und read-only rootfs. |

## 9. Nächste Session

**S02** – B1 (Schritte 1–3): Seed-RNG, sicherer Formelparser, Proben, Ergebnisgrade, DC-Formeln und `docs/rules.md`.
