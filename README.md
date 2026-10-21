# AI RPG

Ein **Solo-Tabletop-Rollenspiel mit KI-Spielleitung**. Du beschreibst frei, was deine Figur tut; eine KI erzählt, und das Spiel löst Aktionen mit echten Regeln und echten Würfeln auf. Die Welt bleibt bestehen: Orte, Personen, Gegenstände, Fraktionen, Quests und Zeit, und sie lebt weiter, auch wenn du nicht hinsiehst.

- **Beliebige Welten:** Weltprofile für Fantasy, Raumstation, Gegenwart oder eigene Settings, mit passendem Aussehen (Themes `fantasy`, `cyberpunk`, `journal`).
- **Echte Regeln:** W20-Proben gegen DCs nach Schwierigkeit und Ortslevel, Kampf, Erfahrung, Bedürfnisse, Ausrüstung mit Seltenheit, Crafting, Handel, Module, Implantate, Zauber. Die KI schlägt vor, das Backend rechnet und prüft.
- **Lebendige Welt:** Kalender, Wetter, Tagesabläufe von NPCs, Ereignisse, Fraktionen und Ruf, Neuigkeiten bei der Rückkehr.
- **Werkzeuge:** Spielleitermodus, Slash-Befehle, Story-Tools mit Export, Lorebooks, Karten, Spielstände mit Wiederherstellung, optionale Bilder.
- **Jeder KI-Anbieter**, den LiteLLM kennt: extern (NVIDIA, OpenRouter …) oder selbstgehostet (Ollama, vLLM, llama.cpp-Server, LM Studio).
- **Mehrsprachig:** Oberfläche Englisch und Deutsch, Erzählung in jeder Sprache des Modells.

```
Browser ──► frontend (nginx: React-Build, Proxy /api) ──► backend (FastAPI)
                                                           ├─ domain/       Regeln und Zustand (autoritativ)
                                                           ├─ ai/           LiteLLM-Gateway, Prompts, Validierung
                                                           └─ persistence/  JSON-Dateien atomar → Volume /data
```

**Status:** spielbar im Browser per Docker; Backend-, Frontend- und E2E-Suiten grün, Spielfluss mit echter KI geprüft (Stand 2026-10-20). Für eine Person auf dem eigenen Rechner gedacht: Es gibt keinen Login (siehe [Sicherheit](#sicherheit)).

## Inhalt

- [Schnellstart mit Docker](#schnellstart-mit-docker)
- [Konfiguration](#konfiguration)
- [Entwicklung](#entwicklung)
- [VS Code](#vs-code)
- [Debugging](#debugging)
- [Tests](#tests)
- [API](#api)
- [Betrieb, Backup und Wiederherstellung](#betrieb-backup-und-wiederherstellung)
- [Projektstruktur](#projektstruktur)
- [Dokumentation](#dokumentation)
- [Bekannte Einschränkungen](#bekannte-einschränkungen)
- [Sicherheit](#sicherheit)

## Schnellstart mit Docker

Voraussetzung: Docker mit Compose v2 (getestet mit Docker 28.3, Compose 2.38, macOS).

```bash
cp .env.example .env
```

In `.env` bei `AI_PROVIDERS` den `api_key` eintragen (oder einen anderen Provider, siehe [Konfiguration](#konfiguration)). Dann:

```bash
docker compose up -d --build --wait
```

Das Spiel läuft unter **http://127.0.0.1:8080**. Über „Neues Spiel“ eine Welt wählen, eine Figur bauen, losspielen.

```bash
docker compose down
```

Die Daten bleiben dabei im Volume `ai_rpg_data`. Ohne `.env` (oder ohne Provider) startet die Anwendung trotzdem; die Oberfläche meldet dann „KI nicht konfiguriert“, bestehende Kampagnen lassen sich ansehen.

## Konfiguration

Alle Variablen gelten nur für das Backend und stehen in `.env` im Projektordner (Vorlage: [.env.example](.env.example)). Das Frontend bekommt nie Secrets.

| Variable | Bedeutung | Standard |
|---|---|---|
| `APP_ENV` | `development` \| `test` \| `production` | `development` (Docker: `production`) |
| `DATA_DIR` | Datenverzeichnis für Kampagnen, Snapshots, Bilder | `./data` relativ zu `backend/`; im Container immer `/data` |
| `ALLOWED_ORIGINS` | erlaubte Origins für Mutationen und SSE | `http://localhost:5173,http://127.0.0.1:5173,http://127.0.0.1:8080` |
| `AI_PROVIDERS` | JSON-Liste der Provider, Reihenfolge = Fallback | – |
| `AI_ROUTES` | optional: Zweck → Provider (`narration`, `generation`, `image` …), `null` schaltet ab | erster Provider, Bilder aus |
| `AI_TIMEOUT_SECONDS` / `AI_MAX_RETRIES` | Zeitgrenze (bei Streaming: Stille) und Transport-Retries | 120 / 2 |
| `AI_MAX_CALLS_PER_TURN` | Kostenbremse: KI-Aufrufe pro Zug | 6 |
| `AI_MAX_TOKENS` | Ausgabe-Tokens pro Aufruf (Reasoning-Modelle denken zuerst) | 16000 |
| `AI_GENERATION_TIMEOUT_SECONDS` | Zeitgrenze für Weltgenerierung | 600 |
| `AI_BACKGROUND_ENABLED` | Hintergrundprompts (Zusammenfassungen, Offscreen-NPCs, Plot) | `true` |
| `AI_DEBUG_LOG_PROMPTS` | Volltext-Prompts nach `DATA_DIR/debug/` | `false` |
| `RUN_EXTERNAL_AI_TESTS` | aktiviert die Smoke-Tests gegen echte Provider (nur aus der Shell, nie aus `.env`) | `0` |

### KI-Provider

Jeder Eintrag in `AI_PROVIDERS` trägt seinen Key selbst im Feld `api_key`. Empfohlen (gemessen in [docs/ai-provider-notes.md](docs/ai-provider-notes.md)):

```dotenv
AI_PROVIDERS=[{"name":"nvidia-nemotron","model":"nvidia_nim/nvidia/nemotron-3-ultra-550b-a55b","api_base":"https://integrate.api.nvidia.com/v1","api_key":"<dein-key>","stream":true}]
```

- **`stream`** ist Pflicht. `true` streamt jeden Aufruf; die Zeitgrenze misst dann nur die Stille, langsame Modelle laufen durch. `false` nur für Server ohne Streaming.
- **Weitere Felder:** `timeout`, `max_concurrency`, `system_prompt_append`, `prefill`, `extra` (LiteLLM-Optionen wie `{"temperature":0.7}`).
- **Mehrere Provider:** weitere Einträge; die Reihenfolge ist die Fallback-Reihenfolge.
- **Selbstgehostet** (Server läuft separat): `{"name":"local","model":"ollama/qwen2.5:14b","api_base":"http://localhost:11434","stream":true}`. Aus Docker heraus heißt der Host `host.docker.internal`.
- **Bilder** nur mit einem Provider unter `AI_ROUTES.image`.
- Prüfen: `curl -s http://127.0.0.1:8080/api/v1/ai/health` zeigt Namen, Modelle und Routen, nie Keys.

## Entwicklung

### Voraussetzungen

| Werkzeug | Version | Wofür |
|---|---|---|
| [uv](https://docs.astral.sh/uv/) | 0.10+ | Python 3.12 und Backend-Abhängigkeiten (`uv` lädt Python selbst) |
| Node.js | 24 (`frontend/.nvmrc`) | Frontend |
| Docker + Compose v2 | 28 / 2.38 | Container-Betrieb, Dev-Stack, E2E gegen Docker |
| VS Code | aktuell | empfohlene IDE, siehe [VS Code](#vs-code) |

### Einrichten

```bash
cp .env.example .env
```

```bash
cd backend && uv sync
```

```bash
cd frontend && npm ci && npx playwright install chromium
```

`uv sync` legt `backend/.venv` an (mit Dev-Werkzeugen: pytest, ruff, mypy, debugpy). Playwright braucht Chromium nur für die E2E-Tests.

### Lokal starten

Backend (liest `.env` aus dem Projektordner, startet aber auch ohne):

```bash
cd backend && uv run uvicorn app.main:app --reload --port 8000
```

Frontend in einem zweiten Terminal:

```bash
cd frontend && npm run dev
```

Das Spiel läuft unter **http://localhost:5173**; Vite leitet `/api` an `http://127.0.0.1:8000` weiter (anderes Ziel: `BACKEND_URL`). Die API-Doku liegt unter http://127.0.0.1:8000/api/v1/docs.

Spielen ohne echte KI: Das Backend mit Fake-KI ist das, was auch die E2E-Tests nutzen.

```bash
cd backend && APP_ENV=test DATA_DIR=.e2e-data AI_FAKE_SCRIPT=.e2e-fake-ai.json uv run python -m tests.e2e_server --write-script
```

Es lauscht auf Port 8765; das Frontend dazu mit `BACKEND_URL=http://127.0.0.1:8765 npm run dev`.

### Entwicklung in Docker

```bash
docker compose -f compose.yaml -f compose.dev.yaml up --build
```

Backend mit `uvicorn --reload` auf dem eingebundenen `backend/app` und **debugpy auf 127.0.0.1:5678**, Frontend als Vite-Dev-Server mit Hot Reload, beides unter http://127.0.0.1:8080. Änderungen am Code wirken sofort; neue Abhängigkeiten brauchen `--build`.

### Entwicklungszyklus

1. **Branch** von `main` anlegen.
2. **Test zuerst** schreiben (Backend `backend/tests/…`, Frontend `*.test.tsx` neben der Komponente, E2E `frontend/e2e/`).
3. **Umsetzen** in der richtigen Schicht (Regeln in `domain/`, Abläufe in `application/`, HTTP in `api/v1/`; im Frontend nur Darstellung). Regeln: [AGENTS.md](AGENTS.md), [backend/AGENTS.md](backend/AGENTS.md), [frontend/AGENTS.md](frontend/AGENTS.md).
4. **Gezielt testen** im Test Explorer von VS Code oder per `uv run pytest tests/…` bzw. `npm test -- <datei>`.
5. **API geändert?** OpenAPI neu exportieren und Typen erzeugen:
   ```bash
   cd backend && uv run python -m tests.api.test_openapi
   ```
   ```bash
   cd frontend && npm run generate:api
   ```
6. **Vollständig prüfen** (Tasks `backend: check`, `frontend: check`, `e2e: local` in VS Code oder die Befehle unter [Tests](#tests)).
7. **Doku** nachziehen (README, Architektur, Regeln, Backlog) und mit Conventional Commits committen (`feat:`, `fix:`, `docs:` …).

## VS Code

Das Repository bringt eine Konfiguration mit (`.vscode/`). Beim Öffnen schlägt VS Code die empfohlenen Erweiterungen vor.

| Erweiterung | Wofür |
|---|---|
| Python (`ms-python.python`), Python Debugger (`ms-python.debugpy`) | Interpreter `backend/.venv`, pytest im Test Explorer, Debugging |
| Ruff (`charliermarsh.ruff`) | Lint und Formatierung beim Speichern |
| Mypy Type Checker (`ms-python.mypy-type-checker`) | strikte Typprüfung im Editor |
| ESLint (`dbaeumer.vscode-eslint`) | Lint im Frontend |
| Tailwind CSS IntelliSense (`bradlc.vscode-tailwindcss`) | Klassen und Tokens |
| Vitest (`vitest.explorer`) | Frontend-Tests im Test Explorer, inkl. Debug |
| Playwright Test (`ms-playwright.playwright`) | E2E-Tests starten, debuggen, Locator wählen |
| Container Tools (`ms-azuretools.vscode-containers`) | Container, Logs, Compose |
| YAML (`redhat.vscode-yaml`), DotENV (`mikestead.dotenv`) | Compose, Definitionen, `.env` |

**Einstellungen** (`.vscode/settings.json`): Interpreter `backend/.venv/bin/python`, pytest mit Arbeitsverzeichnis `backend/`, Formatieren mit Ruff beim Speichern, TypeScript aus `frontend/node_modules`, ESLint und Vitest auf `frontend/`.

**Debug-Konfigurationen** (`.vscode/launch.json`, Run and Debug):

| Konfiguration | Was passiert |
|---|---|
| Backend: uvicorn (local) | startet das Backend mit `--reload` unter dem Debugger auf Port 8000 |
| Backend: E2E server with fake AI (local) | Backend mit Fake-KI auf Port 8765, Daten in `backend/.e2e-data/` |
| Backend: attach to Docker (compose.dev.yaml) | hängt sich an das Backend im Dev-Container (Port 5678) |
| Frontend: Chrome (Vite, 5173) | startet den Task `frontend: dev` und öffnet Chrome mit Breakpoints im TypeScript-Code |
| Frontend: Chrome (Docker dev, 8080) | Chrome gegen den Vite-Server im Dev-Container |
| Full stack (local) | Backend und Frontend zusammen |

**Tasks** (`.vscode/tasks.json`, „Run Task“): `frontend: dev`, `docker: dev up`, `backend: check`, `frontend: check`, `e2e: local`.

## Debugging

### Lokal

- **Backend:** Breakpoint setzen, „Backend: uvicorn (local)“ starten (F5), im Browser oder per `curl` die Route auslösen. Ohne VS Code: `uv run python -m debugpy --listen 127.0.0.1:5679 --wait-for-client -m uvicorn app.main:app --port 8000` und mit einem beliebigen DAP-Client verbinden.
- **Frontend:** „Frontend: Chrome (Vite, 5173)“ starten; Breakpoints in `.tsx`-Dateien greifen über die Source Maps von Vite. Alternativ die Chrome DevTools mit React Developer Tools; Serverantworten im Netzwerk-Tab.
- **Tests:** Im Test Explorer neben jedem Test „Debug Test“ (pytest, Vitest). Playwright: über die Erweiterung oder `cd frontend && npx playwright test e2e/<datei> --debug` bzw. `--ui`.

### In Docker (Remote-Debugging)

1. Dev-Stack starten (Task `docker: dev up` oder `docker compose -f compose.yaml -f compose.dev.yaml up --build`). Das Backend läuft unter debugpy, der Port 5678 ist nur auf `127.0.0.1` veröffentlicht.
2. In VS Code „Backend: attach to Docker (compose.dev.yaml)“ starten. Die Pfade werden abgebildet (`backend/app` ↔ `/app/app`); VS Code hängt sich automatisch auch an den uvicorn-Worker, der die Anfragen bearbeitet.
3. Breakpoint setzen (z. B. in `backend/app/api/v1/health.py`) und http://127.0.0.1:8080/api/v1/health aufrufen.

Nach einer Codeänderung startet uvicorn den Worker neu; der Debugger bleibt verbunden und hängt sich an den neuen Worker.

### Nützliche Spuren

- **Logs:** `docker compose logs -f backend` (JSON, eine Zeile pro Ereignis, mit `request_id`, `campaign_id`, `turn_id`). KI-Aufrufe loggen Zweck, Modell, Tokens, Latenz, Versuche und Ergebnis, nie Prompt-Text. Filtern z. B. mit `| grep '"ai_'`.
- **`request_id`:** steht in jeder Fehlerantwort und in der UI bei Fehlern; damit die passende Logzeile finden.
- **Zugprotokoll:** `DATA_DIR/campaigns/<id>/turns/<turn_id>.json` mit Würfen, DCs, angewandten und verworfenen Vorschlägen samt Grund. In der UI: Einstellungen → Debug-Details.
- **Prompts im Volltext:** `AI_DEBUG_LOG_PROMPTS=true` schreibt sie nach `DATA_DIR/debug/` (nur lokal einschalten).
- **Zustand:** `DATA_DIR/campaigns/<id>/state.json` ist lesbares JSON; im Container: `docker compose exec backend cat /data/campaigns/<id>/state.json`.
- **Diagnose-Seite** in der UI und `GET /api/v1/health`, `GET /api/v1/ai/health`.

## Tests

| Was | Befehl | Netz |
|---|---|---|
| Backend: Lint, Format, Typen, Tests | `cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy app && uv run pytest -q` | nein |
| Frontend: Typen, Lint, Tests, Build | `cd frontend && npm run typecheck && npm run lint && npm test -- --run && npm run build` | nein |
| E2E (startet Backend mit Fake-KI und Vite selbst) | `cd frontend && npm run test:e2e` | nein |
| E2E gegen Docker | siehe unten | nein |
| Performance (nach `npm run build`) | `cd frontend && npm run lighthouse` | nein |
| API-Typen ohne Drift | `cd frontend && npm run check:api` | nein |
| Docker-Basis | `docker compose build && docker compose up -d --wait && curl -fsS http://127.0.0.1:8080/api/v1/health && docker compose down` | Registry |
| Smoke gegen echte Provider (kostet) | `cd backend && RUN_EXTERNAL_AI_TESTS=1 uv run pytest -m external_ai -s` | **ja** |

Stand 2026-10-21: Backend 1086 bestanden, 12 übersprungen (die Smoke-Tests); Vitest 287; Playwright 57 lokal, 54 gegen Docker (3 Tests der Dev-Seite `/_design` nur lokal); Smoke 12/12 mit nemotron.

- Die Backend-Suite ist **offline**: Jeder Netzwerkversuch lässt den Test scheitern, jede Antwort wird auf einen Kanarien-Key geprüft, und Tests dürfen nur unter `tmp_path` schreiben (während eines Laufs keine Dateien im Repository ändern, sonst meldet der Wächter einen Fehler).
- Die E2E-Suite braucht `uv sync` im Backend und einmalig `npx playwright install chromium`; sie nutzt die Ports 8765 und 5174.
- Prompt-Snapshots neu erzeugen: `cd backend && uv run python -m tests.unit.ai.test_prompts`.
- Demo-Kampagne (deterministisch, Fake-KI): `cd backend && uv run python -m tests.demo <data_dir>`.

**E2E gegen Docker** (Produktions-Stack vorher stoppen, beide nutzen Port 8080):

```bash
docker compose -p ai_rpg_e2e -f compose.yaml -f compose.e2e.yaml up -d --build --wait
```

```bash
cd frontend && E2E_BASE_URL=http://127.0.0.1:8080 npm run test:e2e
```

```bash
docker compose -p ai_rpg_e2e -f compose.yaml -f compose.e2e.yaml down -v
```

`down -v` löscht nur das Test-Volume `ai_rpg_e2e_data`.

## API

REST unter `/api/v1`, Zugfortschritt per SSE. Vertrag: `backend/openapi.json` bzw. Swagger unter `/api/v1/docs`. Fehler kommen als Problem Details mit stabilem `code` und `request_id`. Details: [Architektur §9](docs/architecture.md#9-api).

Ein Spiel komplett per `curl` (lokales Backend; mit Docker `API=http://127.0.0.1:8080/api/v1`):

```bash
API=http://127.0.0.1:8000/api/v1
```

```bash
curl -s $API/world-profiles | jq -r '.profiles[].profile.id'
```

Neues Spiel (mehrere KI-Aufrufe, je nach Modell einige Minuten; `language` setzt die Erzählsprache):

```bash
curl -s -X POST $API/campaigns -H 'Content-Type: application/json' -d '{"name": "Valley Days", "world_profile_id": "frontier-fantasy", "language": "de"}' | jq -r '.intro'
```

```bash
curl -s $API/campaigns/valley-days/scene | jq '{ort: .location.name, ausgaenge: [.exits[] | {id, to_location_id, travel_minutes, explored}]}'
```

Ein Zug (202), Ereignisse per SSE, dann das Ergebnis. Eine wiederholte `client_turn_id` spielt den Zug nicht noch einmal:

```bash
curl -s -X POST $API/campaigns/valley-days/turns -H 'Content-Type: application/json' -d '{"client_turn_id": "t1", "text": "Ich sehe mich auf dem Platz um."}' | jq -r '.status'
```

```bash
curl -sN $API/campaigns/valley-days/turns/t1/events
```

```bash
curl -s $API/campaigns/valley-days/turns/t1 | jq '{status, outcome, narration, applied: [.applied[].change.type], rejected: [.rejected[].code]}'
```

Bietet die Geschichte eine Quest an, antwortet der nächste Zug mit 409 `pending_choice`, bis das Angebot beantwortet ist (die UI zeigt dafür einen Dialog):

```bash
curl -s $API/campaigns/valley-days/quest-offers | jq '.'
```

Durch einen Ausgang gehen (ein unerkundeter Ort wird dabei erzeugt):

```bash
EXIT=$(curl -s $API/campaigns/valley-days/scene | jq -r '.exits[0].id')
curl -s -X POST $API/campaigns/valley-days/move -H 'Content-Type: application/json' -d "{\"exit_id\": \"$EXIT\"}" | jq -r '.location.name'
```

Verlauf und Spielstände:

```bash
curl -s "$API/campaigns/valley-days/history?limit=5" | jq -r '.[] | "\(.kind): \(.content)"'
```

```bash
curl -s -X POST $API/campaigns/valley-days/snapshots | jq -r '.id'
```

## Betrieb, Backup und Wiederherstellung

| Zweck | Befehl |
|---|---|
| Bauen und starten | `docker compose up -d --build --wait` |
| Status und Health | `docker compose ps` · `curl -fsS http://127.0.0.1:8080/api/v1/health` |
| Logs | `docker compose logs -f backend` |
| Neustart (Kampagnen bleiben) | `docker compose restart` |
| Stoppen (Daten bleiben im Volume) | `docker compose down` |
| Update | `git pull`, dann `docker compose up -d --build --wait` |

**Backup** des Volumes `ai_rpg_data` als Archiv im aktuellen Verzeichnis:

```bash
docker run --rm -v ai_rpg_data:/data -v "$PWD":/backup alpine tar czf /backup/ai_rpg_data-$(date +%F).tgz /data
```

**Wiederherstellung** (überschreibt gleichnamige Dateien, neuere Kampagnen bleiben stehen):

```bash
docker compose stop backend
```

```bash
docker run --rm -v ai_rpg_data:/data -v "$PWD":/backup alpine sh -c "cd / && tar xzf /backup/<datei>.tgz"
```

```bash
docker compose start backend
```

Für einen exakten Stand des Archivs vorher ein Backup ziehen und das Volume leeren (`docker compose down`, `docker volume rm ai_rpg_data`; das löscht alle Spielstände im Volume).

**Eine einzelne Kampagne zurückholen:**

- **Aus einem Snapshot:** in der UI unter „Spielstände“ oder per `POST /api/v1/campaigns/{id}/snapshots/{sid}/restore`. Der aktuelle Stand wird vorher als `pre-restore` gesichert, die Wiederherstellung ist also umkehrbar.
- **Gelöschte Kampagne:** Löschen verschiebt nach `trash/campaigns/<id>-<zeitstempel>/`. Bei gestopptem Backend das Verzeichnis nach `campaigns/<id>/` zurückverschieben.
- **Beschädigter Spielstand** (`campaign_corrupt`): wird nie automatisch repariert oder gelöscht. Einen Snapshot wiederherstellen oder die Datei aus dem Backup zurückspielen.

**Datenverzeichnis:**

| Pfad | Inhalt |
|---|---|
| `campaigns/<id>/campaign.json` | Name, Besitzer, Version, Zeitstempel |
| `campaigns/<id>/state.json` | gesamter Spielzustand, atomar geschrieben |
| `campaigns/<id>/snapshots/` | Autosaves und manuelle Spielstände (die letzten 20) |
| `campaigns/<id>/turns/` | Zugprotokolle |
| `world-profiles/` | eigene Weltprofile |
| `images/` | Bilder und Bildjobs |
| `trash/` | gelöschte Kampagnen und aus der Rotation gefallene Snapshots (wird nie automatisch geleert) |

## Projektstruktur

```
.
├── README.md, AGENTS.md      Einstieg und Projektregeln
├── .env.example              Vorlage für die lokale Konfiguration (.env ist gitignored)
├── compose.yaml              Betrieb: Backend + nginx-Frontend, Volume ai_rpg_data, nur 127.0.0.1:8080
├── compose.dev.yaml          Überlagerung: Hot Reload, debugpy auf 127.0.0.1:5678, Vite-Dev-Server
├── compose.e2e.yaml          Überlagerung: Backend mit Fake-KI für Playwright
├── .vscode/                  Erweiterungen, Einstellungen, Debug-Konfigurationen, Tasks
├── backend/                  FastAPI-Backend (app/, tests/, Dockerfile mit Zielen runtime, dev, e2e)
├── frontend/                 React-Frontend (src/, e2e/, scripts/, Dockerfile, nginx.conf)
└── docs/                     Vision, Architektur, Regeln, Datenmodell, Provider-Notizen, Backlog
```

## Dokumentation

- [Vision](docs/vision.md): was das Spiel sein soll
- [Architektur](docs/architecture.md): Aufbau, Entscheidungen, KI, Persistenz, API, Docker, Tests
- [Spielregeln](docs/rules.md): alle Formeln und Grenzen
- [Datenmodell](docs/data-model.md): Spielzustand und Invarianten
- [KI-Provider-Notizen](docs/ai-provider-notes.md): gemessene Modelle, Empfehlung
- [Backlog](docs/backlog.md): Vereinfachungen, Ideen, offene Punkte
- Regeln für Mitwirkende und Agenten: [AGENTS.md](AGENTS.md), [backend/AGENTS.md](backend/AGENTS.md), [frontend/AGENTS.md](frontend/AGENTS.md)

## Bekannte Einschränkungen

- **Eine Person, ein Rechner:** kein Login, ein Backend-Prozess pro Datenverzeichnis (ein zweiter gleichzeitiger Schreiber bekommt 409).
- **Modellabhängig:** Tempo und Zuverlässigkeit hängen stark vom Modell ab. Mit `nvidia/nemotron-3-ultra-550b-a55b` dauert ein neues Spiel rund 4–5 min und ein Zug 30–150 s; langsame Reasoning-Modelle brauchen ein Vielfaches und scheitern öfter an Schemas ([Provider-Notizen](docs/ai-provider-notes.md)). Ein Zug braucht meist 3 KI-Aufrufe (höchstens `AI_MAX_CALLS_PER_TURN`), jeder mit bis zu 3 Reparaturversuchen.
- **Reisen im Zug:** Sagt der Spieler, dass er zu einem angrenzenden oder schon besuchten Ort geht, reist ein erfolgreicher Zug vor der Erzählung dorthin (mit Gruppe und genannten Begleitern); ein gescheiterter bleibt stehen. Ziele, die weder angrenzen noch besucht sind, erkennt der Zug nicht als Reise.
- **Neue NPCs aus einem Zug** sind zunächst schlicht; ein Hintergrundjob ergänzt ihre Werte (nur mit Hintergrundaufrufen).
- **Bilder** gibt es nur mit einem unter `AI_ROUTES.image` gerouteten Provider; getestet sind sie bisher nur mit der Fake-KI. Uploads bis 10 MiB, Anfragen bis 16 MiB.
- **Sprachlisten** (Slopwords, Namen, Tropen) gibt es auf Englisch und Deutsch; in anderen Kampagnensprachen sind diese Detektoren aus.
- **Oberfläche:** Tooltips stehen an Namen in der Szene, nicht im Erzähltext; der Handelsdialog zeigt Stückpreise und die Abrechnung, keine eigenen Summen; Wurfkarten gibt es für die letzten 50 Züge.
- **Mobil:** Die Abenteuer-Ansicht lädt im Lighthouse-Desktop-Profil in 0,7 s, im simulierten langsamen 4G in 3,3 s.
- **Papierkorb** wird nie geleert; wer Platz braucht, leert `DATA_DIR/trash` selbst.
- **Plattform:** Docker-Betrieb ist unter macOS getestet. Hängt `docker build` bei „load metadata for docker.io/library/…“, liegt es am Registry-Proxy von Docker Desktop: das Image einzeln ziehen (`docker pull python:3.12-slim`, `docker pull node:24-alpine`) oder Docker Desktop neu starten.

Alle offenen Punkte und Ideen: [Backlog](docs/backlog.md).

## Sicherheit

- Secrets nur in `.env` (gitignored), nur für das Backend. Sie erscheinen nie in Antworten, Logs, Images oder im Frontend-Bundle; die Tests prüfen das mit einem Kanarien-Key, der Build mit `scripts/check-dist.mjs`.
- Compose veröffentlicht nur `127.0.0.1:8080`; das Backend hat keinen eigenen Port. Den Debug-Port 5678 gibt es nur im Dev-Stack und nur auf `127.0.0.1`. Container laufen ohne root und mit schreibgeschütztem Dateisystem.
- Keine Prozessausführung, kein Code-Laden, Pfade nur aus validierten IDs.
- **Nicht ins Netz stellen:** Es gibt keinen Login. Wer das Spiel im LAN oder Internet betreiben will, braucht vorher Authentifizierung (Backlog BL-27).
