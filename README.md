# AI RPG – Migration zu FastAPI + React

Ein Solo-Tabletop-Rollenspiel mit KI-Spielleitung. Es spielt in beliebigen Welten, löst Aktionen mit echten Regeln und Würfeln auf und hält einen dauerhaften Weltzustand. Dieses Repository überführt das bestehende Node.js-Projekt (`legacy/`) in eine modulare Architektur: **Python/FastAPI-Backend**, **React/TypeScript-Frontend** und **Docker**.

Produktvision: [docs/vision.md](docs/vision.md)

## Status

> **Stand 2026-10-20: lauffähig (Docker), abgenommen (I2, S51).** `docker compose up -d --build` startet die ganze Anwendung unter `http://127.0.0.1:8080`; mit echter KI im Container geprüft: neues Spiel → 5 Züge → Bewegung → Speichern → Neustart → Weiterspielen (Modell `nvidia_nim/nvidia/nemotron-3-ultra-550b-a55b`, siehe [Provider-Notizen](docs/ai-provider-notes.md)). Tests am 2026-10-20: Backend 1072 bestanden, 12 übersprungen (externe Smoke-Tests ohne `RUN_EXTERNAL_AI_TESTS`); externe Smoke-Tests 12/12 mit nemotron; Frontend Vitest 278; Playwright 57 (lokal) und 54 + 3 übersprungen (gegen Docker); Backup und Restore real durchgespielt. Abnahme-Checkliste mit Nachweisen: [progress.md, Eintrag S51](docs/progress.md).

> **Stand 2026-10-14: Backend-Phasen B0–B8 abgeschlossen (S01–S14, S22–S41, S43–S46, S49). Das Backend ist im Backend-Anteil paritätsvollständig und gehärtet; das Spiel ist über die HTTP-API spielbar** (siehe „Spielen über die API“). Die API umfasst:
> - neues Spiel aus einem Weltprofil, mit KI-generierter Startregion und Intro;
> - Züge mit Präfixen, Deutung, Probe, Erzählung, Kampf, NPC-Zügen, Ereignissen und validierten Zustandsänderungen;
> - Bewegung, Schnellreise, Karten, Party, Dispositionen, Fraktionen, Handel, Crafting, Module, Implantate, Zauber, Quests, Fähigkeitswahl;
> - Kalender und Wetter, eine lebendige Welt (Tagesabläufe, Offscreen-Aktionen wichtiger NPCs) und Hintergrundjobs mit Budget;
> - Speichern, Laden und Snapshots;
> - Spielleitermodus mit Werkzeugen, Regeln pro Kampagne, Fahrzeuge, Ortsgefahr, versteckte NPCs, Lorebooks, Mysteries, Plotnotizen, Export und Bilder (optional, nur mit Bild-Provider).
>
> B6 bis B8 sind nur offline mit Fake-KI getestet; gegen den echten Provider bestätigt ist der Stand von B5 (neues Spiel, Zug, Bewegung). Mit dem Testmodell ist das sehr langsam (neues Spiel 26 min, Zug 5 min); siehe [Bericht B5 §6](docs/reports/2026-10-13-B5-kernschleife-api.md). `frontend/` enthält seit S15 (F0) das Gerüst und seit S16 (F1, 2026-10-18) das Designsystem: drei Themes (`fantasy`, `cyberpunk`, `journal`), Primitives, Effekte, Demo-Seite `/_design` (nur Dev); seit S17 (F2) App-Shell, Kampagnenliste mit Löschen in den Papierkorb, Spielstände (sichern, wiederherstellen), Einstellungen (UI-Sprache, Standard-Theme), Diagnose und Banner „KI nicht konfiguriert“; seit S18 (F3) das Formular „Neues Spiel“ (Weltprofil mit Theme-Vorschau, Kampagnensprache, Charakter, Punkte nach Backend-Grenzen, Fortschritt per SSE mit Abbruch, als Weltprofil speichern); seit S19 (F4) die Abenteuer-Ansicht (Verlauf, Eingabe mit Präfixhilfe, Live-Erzählung per SSE, Wurfkarten, gruppierte Änderungen, Szene mit Ausgängen, Sperren-Dialog, mobil Geschichte/Szene, im Theme des Weltprofils); seit S20 (F5) Charakterbogen (Gesundheit, Erfahrung, Bedürfnisse, Status, Werte mit Aufschlüsselung der Modifikatoren, Fertigkeit steigern, Fähigkeiten), Ausrüstung und Inventar (Anlegen, Ablegen, Aufheben in der Szene), Quests mit Angeboten und die Fähigkeitswahl nach einem Level-up (Basis). Seit S21 (I1, 2026-10-20) startet die Anwendung per `docker compose up -d --build` und ist unter `http://127.0.0.1:8080` im Browser spielbar (siehe „Docker“); seit S51 (2026-10-20) ist das auch mit echter KI im Container abgenommen.

| Bereich | Stand |
|---|---|
| Altprojekt `legacy/` | vorhanden und unverändert; Legacy-Tests: 2235 von 2290 grün (Lauf in einer Scratch-Kopie) |
| Feature-Inventar | erstellt: 149 Funktionen (FP-001 bis FP-182, nicht lückenlos nummeriert; FP-180 bis FP-182 nach Legacy-Doku rekonstruiert), dazu EX, TI, NF und BUG ([feature-parity.md](docs/feature-parity.md)) |
| Architektur und Roadmaps | erstellt, Entscheidungen eingearbeitet, freigegeben |
| Backend | B0–B6 fertig: Gerüst, Domänenkern, Spielzustand und Persistenz (Legacy-Korpus 28/28), KI-Gateway (B4 extern bestätigt), Kernschleife und API v1 (B5), Spielsysteme und lebendige Welt (B6, mit Fake-KI; [Bericht](docs/reports/2026-10-14-B6-spielsysteme-lebendige-welt.md)), Spielleitung, weitere Systeme und Bilder (B7, mit Fake-KI; [Bericht](docs/reports/2026-10-14-B7-spielleitung-systeme-bilder.md)), Härtung und Paritätsabnahme (B8; [Bericht](docs/reports/2026-10-14-B8-haertung-paritaet.md)). `uv run pytest` 1072 grün, 12 übersprungen (S51, 2026-10-20) |
| Frontend | F0 fertig (S15): Vite, React 18, TS strict, Tailwind 4, TanStack Query, React Router, i18n en/de, `schema.d.ts` aus OpenAPI, `client.ts`, `sse.ts`; F1 fertig (S16): Theme-System mit `fantasy`, `cyberpunk`, `journal`, Primitives, Effekte, `/_design`; F2 fertig (S17): App-Shell, Kampagnen, Spielstände, Einstellungen, Diagnose; F3 fertig (S18): neues Spiel und Weltprofile (Basis); F4 fertig (S19): Abenteuer-Ansicht; F5 fertig (S20): Charakterbogen, Inventar, Ausrüstung, Quests, Fähigkeitswahl (Basis); F6 fertig (S24–S42): Zeit und Wetter, Weltprofil-Editor mit Kalender, Kampf-UI, Gruppe, Fraktionen, NPC-Ansicht, Behälter, Crafting, Handel, Modul-Werkbank, Implantate, Zauber, Fähigkeitswahl vollständig, Aktionsvorschläge, Quest-Verwaltung, Regeln & Darstellung, Karten mit Listen-Alternative, Favoriten, Schnellreise, Neuigkeiten; F7 fertig (S47, S48): Spielleitermodus (deutlich gekennzeichnet) mit Werkzeugen und NPC-Bearbeitung, Slash-Befehle mit Autovervollständigung, Story-Tools mit Export, Lorebooks, Beziehungsgraph mit Liste, Kontextmenü und Wege per Ziehen auf der Karte, Bilder (Anzeige, Anfrage, Upload, Jobstatus, Platzhalter, Lightbox), Tooltips, Statistik, optionaler Ton, Debug-Details; F8 fertig (S50): Qualitätsabnahme – axe ohne serious/critical, kein Überlauf und Screenshots bei 375/768/1280 px für jede Route in jedem Theme, deutsche UI vollständig, Tastatur-Durchlauf, Lighthouse (LCP Abenteuer 0,7 s Desktop; Mobil-4G 3,3 s, siehe Einschränkungen), Bildschirme bei Bedarf geladen; dazu Kampagne umbenennen, Reise abbrechen, Wurfkarten älterer Züge. 278 Vitest-Tests, 57 Playwright-Tests (gegen das Backend mit Fake-KI) grün |
| Docker | I1 fertig (S21, 2026-10-20): `compose.yaml` (Backend und nginx, non-root, read-only, Healthchecks, Volume `ai_rpg_data`, nur `127.0.0.1:8080`), `compose.dev.yaml` (Hot-Reload), `compose.e2e.yaml` (Fake-KI); E2E-Suite gegen Docker grün, Neustart behält Kampagnen, Backup und Restore real durchgespielt, keine Secrets in den Images. Abnahme I2 (S51, 2026-10-20): echte KI im Container, E2E gegen Docker 54 + 3 übersprungen, Backup und Restore mit einer echten Kampagne; `DATA_DIR` im Compose fest auf `/data` (eine `.env` aus `.env.example` zeigte sonst auf das schreibgeschützte `/app/data`) |

## Architekturüberblick

```
Browser ──► frontend (nginx: React-Build, Proxy /api) ──► backend (FastAPI)
                                                           ├─ domain/       Regeln & Zustand (autoritativ)
                                                           ├─ ai/           LiteLLM-Gateway, Prompts, Validierung
                                                           └─ persistence/  JSON-Dateien atomar → Volume /data
```

- Das **Backend** ist die einzige Quelle für Spielzustand, Regeln und Würfe.
- Die **KI** schlägt nur vor; das Backend validiert und wendet atomar an.
- **Provider** werden über LiteLLM angebunden (extern oder selbstgehostet) und ausschließlich per Umgebungsvariable konfiguriert.
- **Sprache:** UI auf Englisch und Deutsch (i18n), Erzählung in der Sprache der Kampagne, Spieldaten sprachneutral.

Details: [docs/architecture.md](docs/architecture.md).

## Verzeichnisstruktur

```
.
├── AGENTS.md               Projektregeln (Phasen, Freigabe, Sicherheit, Tests)
├── README.md               dieses Dokument
├── .env.example            Vorlage für lokale Konfiguration (keine echten Werte)
├── .env                    lokale Konfiguration inkl. OpenRouter-Dev-Key (gitignored)
├── .gitignore
├── compose.yaml            Docker: Backend und nginx-Frontend (Produktion)
├── compose.dev.yaml        Docker: Hot-Reload (Überlagerung)
├── compose.e2e.yaml        Docker: Backend mit Fake-KI für die E2E-Suite (Überlagerung)
├── legacy/                 Altprojekt (Node.js, Upstream: envy-ai/ai_rpg) – Vorlage, wird NICHT verändert
├── backend/                FastAPI-Backend (B0–B8), Dockerfile mit Zielen runtime und e2e
├── frontend/               React-Frontend (F0–F8), Dockerfile und nginx.conf
└── docs/
    ├── vision.md
    ├── architecture.md
    ├── feature-parity.md
    ├── progress.md         Übergabeprotokoll zwischen Sessions
    └── roadmap/
        ├── backend.md
        ├── frontend.md
        ├── sessions.md     S01–S51, eine Claude-Sitzung pro Session
        └── prompts.md      Loop-Prompts pro Phase (B0–B8, F0–F8, I1–I2)
```

## Voraussetzungen

Auf dem Entwicklungsrechner am 2026-10-11 gefunden:

| Werkzeug | Gefundene Version | Bedarf |
|---|---|---|
| Python | 3.14.7 (System) | Das Backend nutzt **3.12** (`backend/.python-version`); uv lädt 3.12.13 beim ersten `uv sync` selbst. |
| uv | 0.10.10 | |
| Node.js | 24.13.0 | |
| npm | 11.6.2 | |
| Docker | 28.3.2 | |
| Docker Compose | 2.38.2 | |

Mit diesen Versionen wurden in S01 `uv sync`, die Backend-Tests und `docker build backend` erfolgreich ausgeführt.

## Lokale Entwicklung

```bash
cp .env.example .env
```

Danach in `.env` im Eintrag von `AI_PROVIDERS` den Wert von `api_key` eintragen (selbstgehostete Server brauchen keinen).

Backend (getestet in S01). Es liest `.env` aus dem Projektroot, startet aber auch ohne:

```bash
cd backend && uv sync && uv run uvicorn app.main:app --reload --port 8000
```

Prüfen: `curl http://127.0.0.1:8000/api/v1/health`. Die API-Doku liegt unter `/api/v1/docs`.

Frontend (ab Phase F0):

```bash
cd frontend && npm ci && npm run dev
```

Das Frontend läuft dann unter http://127.0.0.1:5173 und leitet `/api` an das Backend weiter (Ziel `BACKEND_URL`, Standard `http://127.0.0.1:8000`; nur Dev-Server, nie im Bundle). Node-Version: `frontend/.nvmrc`. API-Typen neu erzeugen: `npm run generate:api` (liest `backend/openapi.json`).

## Spielen über die API

Stand B5 (S11–S14): Ein Spiel läuft komplett über die HTTP-API. Voraussetzung: das Backend läuft (siehe oben) und `AI_PROVIDERS` in `.env` enthält einen Provider. Ohne Provider antworten die KI-Routen mit 503 `ai_unavailable`. Ein KI-Aufruf kann je nach Modell eine Minute oder länger dauern (B4: 22–78 s).

```bash
API=http://127.0.0.1:8000/api/v1
```

Mit Docker statt lokalem Backend: `API=http://127.0.0.1:8080/api/v1` (nginx leitet weiter).

Weltprofile ansehen (zwei sind mitgeliefert):

```bash
curl -s $API/world-profiles | jq -r '.profiles[].profile.id'
```

Neues Spiel anlegen (drei KI-Aufrufe: Startregion, Start-Ort, Intro). Ohne `character` gilt die Vorlage des Profils, `language` setzt die Erzählsprache:

```bash
curl -s -X POST $API/campaigns -H 'Content-Type: application/json' -d '{"name": "Valley Days", "world_profile_id": "frontier-fantasy", "language": "de"}' | jq -r '.intro'
```

Szene und Ausgänge:

```bash
curl -s $API/campaigns/valley-days/scene | jq '{ort: .location.name, ausgaenge: [.exits[] | {id, to_location_id, travel_minutes, explored}]}'
```

Einen Zug spielen (202), die Ereignisse per SSE verfolgen, danach das Ergebnis abrufen. Eine wiederholte `client_turn_id` spielt den Zug nicht noch einmal:

```bash
curl -s -X POST $API/campaigns/valley-days/turns -H 'Content-Type: application/json' -d '{"client_turn_id": "t1", "text": "Ich sehe mich auf dem Platz um."}' | jq -r '.status'
```

```bash
curl -sN $API/campaigns/valley-days/turns/t1/events
```

```bash
curl -s $API/campaigns/valley-days/turns/t1 | jq '{status, outcome, narration, applied: [.applied[].change.type], rejected: [.rejected[].code], calls: [.ai_calls[].purpose]}'
```

Durch einen Ausgang gehen (die erste `id` aus der Szene; ein unerkundeter Ort wird dabei erzeugt):

```bash
EXIT=$(curl -s $API/campaigns/valley-days/scene | jq -r '.exits[0].id')
curl -s -X POST $API/campaigns/valley-days/move -H 'Content-Type: application/json' -d "{\"exit_id\": \"$EXIT\"}" | jq -r '.location.name'
```

Verlauf, Quests, Snapshots (nach jedem Zug entsteht ein Autosave):

```bash
curl -s "$API/campaigns/valley-days/history?limit=5" | jq -r '.[] | "\(.kind): \(.content)"'
```

```bash
curl -s $API/campaigns/valley-days/snapshots | jq -r '.[].id'
```

Bietet die Geschichte eine Quest an, antwortet ein weiterer Zug mit 409 `pending_choice`, bis das Angebot beantwortet ist (die UI zeigt dafür einen Dialog):

```bash
curl -s $API/campaigns/valley-days/quest-offers | jq '.'
```

Alle Routen mit Schemas: `/api/v1/docs` (Swagger) oder `backend/openapi.json`. Geprüft am 2026-10-12 mit genau diesen Befehlen gegen ein Backend mit Fake-KI und am 2026-10-20 (S51) gegen Docker mit echtem Provider (`nvidia_nim/nvidia/nemotron-3-ultra-550b-a55b`): neues Spiel 270 s, Züge 27–148 s, Bewegung mit neuem Ort 89 s.

## Docker

Seit I1 (S21, 2026-10-20) startet die ganze Anwendung per Compose: `backend` (uvicorn, non-root, Dateisystem schreibgeschützt bis auf `/data` und `/tmp`) und `frontend` (nginx, non-root, liefert das Bundle aus und leitet `/api` ohne Pufferung weiter, damit SSE live ankommt). Die Daten liegen im Volume `ai_rpg_data`. `.env` ist optional und wird nur dem Backend übergeben.

| Zweck | Befehl |
|---|---|
| Bauen und starten | `docker compose up -d --build` (mit `--wait`: kehrt zurück, sobald beide Healthchecks grün sind) |
| App im Browser | `http://127.0.0.1:8080` |
| Status und Health | `docker compose ps` · `curl -fsS http://127.0.0.1:8080/api/v1/health` |
| Logs | `docker compose logs -f backend` |
| Neustart | `docker compose restart` (Kampagnen bleiben erhalten) |
| Stoppen | `docker compose down` (Daten bleiben im Volume `ai_rpg_data`) |
| Entwicklung mit Hot-Reload | `docker compose -f compose.yaml -f compose.dev.yaml up --build` (Backend `--reload` auf `backend/app`, Frontend als Vite-Dev-Server auf demselben Port 8080) |
| E2E gegen Docker (Fake-KI) | `docker compose -p ai_rpg_e2e -f compose.yaml -f compose.e2e.yaml up -d --build --wait`, dann `cd frontend && E2E_BASE_URL=http://127.0.0.1:8080 npm run test:e2e`; aufräumen mit `docker compose -p ai_rpg_e2e -f compose.yaml -f compose.e2e.yaml down -v` (löscht nur das Test-Volume `ai_rpg_e2e_data`) |

`compose.e2e.yaml` baut das Backend-Ziel `e2e` (mit `tests/` und Fake-KI, liest keine `.env`). Das Produktions-Image (Ziel `runtime`) enthält weder `tests/` noch die Fake-KI. Vor dem E2E-Lauf den Produktions-Stack stoppen, beide nutzen Port 8080.

Backup und Wiederherstellung (Volume `ai_rpg_data`, Archiv im aktuellen Verzeichnis):

| Zweck | Befehl |
|---|---|
| Backup | `docker run --rm -v ai_rpg_data:/data -v "$PWD":/backup alpine tar czf /backup/ai_rpg_data-$(date +%F).tgz /data` |
| Wiederherstellung | `docker compose stop backend`, dann `docker run --rm -v ai_rpg_data:/data -v "$PWD":/backup alpine sh -c "cd / && tar xzf /backup/<datei>.tgz"`, dann `docker compose start backend` |

Die Wiederherstellung überschreibt gleichnamige Dateien und lässt neuere Kampagnen stehen. Für einen exakten Stand des Archivs vorher ein Backup des aktuellen Stands ziehen und das Volume leeren (`docker compose down`, `docker volume rm ai_rpg_data`; das löscht alle Spielstände im Volume).

Aufbau des Datenverzeichnisses (seit B2, Architektur §8.1):

| Pfad | Inhalt |
|---|---|
| `campaigns/<id>/campaign.json` | Name, Besitzer, Version, Zeitstempel |
| `campaigns/<id>/state.json` | der gesamte Spielzustand, atomar geschrieben |
| `campaigns/<id>/snapshots/<seq>-t<zug>-<grund>.json` | Kopien von `state.json` (Standard: die letzten 20; vor jeder Migration und jeder Wiederherstellung automatisch) |
| `trash/campaigns/<id>-<zeitstempel>/` | gelöschte Kampagnen, vollständig |
| `trash/snapshots/<id>/` | aus der Rotation gefallene Snapshots |

Eine einzelne Kampagne wiederherstellen:

- **Aus einem Snapshot:** künftig per `POST /api/v1/campaigns/{id}/snapshots/{sid}/restore` (Phase B5). Im Code heute `CampaignRepository.restore`; der aktuelle Stand wird vorher als Snapshot `pre-restore` gesichert, die Wiederherstellung ist also selbst umkehrbar.
- **Gelöschte Kampagne:** bei gestopptem Backend das Verzeichnis aus `trash/campaigns/` nach `campaigns/<id>/` zurückverschieben (Suffix `-<zeitstempel>` entfernen).
- **Beschädigter Spielstand** (`campaign_corrupt`): Die Datei wird nie automatisch repariert oder gelöscht. Einen Snapshot wiederherstellen oder die Datei aus dem Backup zurückspielen.

Hinweise zum Container-Betrieb:

- Ohne `.env` (oder ohne Provider in `AI_PROVIDERS`) startet die Anwendung trotzdem. Die UI zeigt dann „KI nicht konfiguriert“, bestehende Kampagnen lassen sich ansehen.
- Der Port ist nur an `127.0.0.1:8080` gebunden. Es gibt noch keine Authentifizierung, die Anwendung ist für lokale Einzelnutzung gedacht.
- Selbstgehostete Modellserver auf dem Host erreicht das Backend über `http://host.docker.internal:<port>` (unter Linux per `extra_hosts` mitgeliefert).
- nginx begrenzt Anfragekörper wie das Backend auf 16 MiB und hält Antworten bis zu 1 h offen (Weltgenerierung bis `AI_GENERATION_TIMEOUT_SECONDS`).

## Umgebungsvariablen

Alle Variablen gelten nur für das Backend. Das Frontend erhält keine Secrets.

| Variable | Bedeutung | Standard |
|---|---|---|
| `APP_ENV` | `development` \| `test` \| `production` | `development` |
| `DATA_DIR` | Datenverzeichnis für Kampagnen, Snapshots, Bilder | `./data` (Container: `/data`) |
| `ALLOWED_ORIGINS` | erlaubte Origins für SSE und Mutationen | `http://localhost:5173,http://127.0.0.1:8080` |
| `AI_PROVIDERS` | JSON-Liste der Provider (siehe unten) | – |
| `AI_ROUTES` | optionale Zuordnung von Zweck zu Provider | erster Provider |
| `AI_TIMEOUT_SECONDS` / `AI_MAX_RETRIES` | Timeout und Transport-Retries | 120 / 2 |
| `AI_MAX_CALLS_PER_TURN` | Kostenbremse pro Zug | 6 |
| `AI_MAX_TOKENS` | Ausgabe-Tokens pro Aufruf (Reasoning-Modelle denken zuerst) | 16000 |
| `AI_GENERATION_TIMEOUT_SECONDS` | Timeout für Weltgenerierung (neues Spiel, unerkundete Orte) | 600 |
| `AI_BACKGROUND_ENABLED` | Hintergrundprompts (Zusammenfassungen, Plot) | `true` |
| `AI_DEBUG_LOG_PROMPTS` | Volltext-Prompts in `DATA_DIR/debug/`, nur lokal | `false` |
| `RUN_EXTERNAL_AI_TESTS` | aktiviert die externen Smoke-Tests | `0` |

## Provider-Konfiguration (Beispiel OpenRouter)

Jeder Eintrag in `AI_PROVIDERS` trägt seinen Key selbst im Feld `api_key` (optional). Es gibt keine Key-Variablen pro Anbieter und keine Sonderregeln für einzelne Provider. Die Log-Redaktion kennt die Keys aus `AI_PROVIDERS` und maskiert sie überall.

```dotenv
AI_PROVIDERS=[{"name":"openrouter","model":"openrouter/google/gemma-4-31b-it:free","api_base":"https://openrouter.ai/api/v1","api_key":"<dein-key>","stream":true}]
```

- **Streaming (`"stream"`, Pflichtfeld ohne Standardwert):** Bei `true` wird jeder Aufruf dieses Providers gestreamt. Die Zeitgrenze (`AI_TIMEOUT_SECONDS` bzw. `"timeout"`) misst dann nur die Stille zwischen zwei Teilen der Antwort, langsame Modelle laufen also durch. `false` nur für Server, die nicht streamen können; die Erzählung erscheint dann in einem Stück.

- **Weitere Provider:** zusätzliche Einträge in der Liste. Die Reihenfolge ist zugleich die Fallback-Reihenfolge. Jeder von LiteLLM unterstützte Anbieter ist möglich.
- **Selbstgehostet** (z. B. Ollama auf dem Host, Zugriff aus Docker): `{"name":"local","model":"ollama/qwen2.5:14b","api_base":"http://host.docker.internal:11434"}`. Ein Key ist nicht nötig. Der Modellserver muss separat laufen.
- **Kompatibilität:** Ein Eintrag mit `"api_key"` direkt im JSON wird akzeptiert, ist aber nicht empfohlen.
- **Testmodell (A-04):** In B4 (S10) wurde das Testmodell auf `z-ai/glm-5.3-flash` über NVIDIA gewechselt (das OpenRouter-Gratis-Modell war rate-limitiert) und per Smoke-Test bestätigt; hohe Latenz (22–78 s pro Aufruf), siehe [docs/ai-provider-notes.md](docs/ai-provider-notes.md).

> ℹ️ **Lokaler Dev-Key:** Der OpenRouter-Dev-Key ist bereits in der lokalen `.env` eingetragen (Entscheidung des Nutzers, 2026-10-11). `.env` ist durch `.gitignore` ausgeschlossen. Der Key steht in keiner anderen Datei und darf auch künftig nur in `.env` stehen.

## Tests

| Was | Befehl | Netz? | Stand |
|---|---|---|---|
| Backend, alles offline | `cd backend && uv run pytest` | nein (DNS und Verbindungen gesperrt; jeder Versuch lässt den Test scheitern) | 1072 grün, 12 übersprungen (externe Smoke-Tests ohne `RUN_EXTERNAL_AI_TESTS`) unter macOS (S51, 2026-10-20); B8 zusätzlich im Linux-Container aus `backend/Dockerfile` geprüft; unter Windows ohne Entwicklermodus zusätzlich der Symlink-Test übersprungen (zuletzt B7: 986/8). Davon 59 im Legacy-Testkorpus (liest `legacy/tests/…` nur lesend). Enthalten: suiteweite Kanarien-Prüfung jeder Antwort, Pfad-Fuzzing über alle Routen, Performance (Zug ohne KI-Zeit < 200 ms, 4-MB-Spielstand schreiben < 100 ms) |
| Backend, Lint und Typen | `cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy app` | nein | grün (S51, 2026-10-20) |
| Demo-Kampagne (NF-13) | `cd backend && uv run python -m tests.demo <data_dir>` | nein (Fake-KI) | deterministisch (S14) |
| Externe KI-Smoke-Tests | `RUN_EXTERNAL_AI_TESTS=1 uv run pytest -m external_ai` | **ja**, konfigurierter Provider, ggf. Kosten | S51 (2026-10-20): 12/12 mit `nvidia/nemotron-3-ultra-550b-a55b` in 17 min; mit `z-ai/glm-5.3-flash` 9/12 (Zeitüberschreitungen, neues Spiel 502), siehe [docs/ai-provider-notes.md](docs/ai-provider-notes.md) |
| Frontend | `cd frontend && npm run typecheck && npm run lint && npm test -- --run && npm run build` | nein | grün (S50): 278 Tests; `build` prüft danach `dist/` auf Secret-Muster und MSW (`scripts/check-dist.mjs`); Performance: `npm run lighthouse` nach dem Build |
| End-to-End | `cd frontend && npm run test:e2e` | nein | S51: 57 bestanden; startet selbst das Backend mit Fake-KI (`backend/tests/e2e_server.py`, Port 8765) und Vite (Port 5174): Kampagne nach Reload vorhanden, Spielstand sichern und wiederherstellen, Löschen, Sprache, Theme, axe und Screenshots bei 3 Breiten je Route, `/_design`-Theme-Prüfung. Voraussetzungen: `uv sync` in `backend/`, einmalig `npx playwright install chromium` |
| End-to-End gegen Docker | `docker compose -p ai_rpg_e2e -f compose.yaml -f compose.e2e.yaml up -d --build --wait`, dann `cd frontend && E2E_BASE_URL=http://127.0.0.1:8080 npm run test:e2e` | nein | S51: 54 bestanden, 3 übersprungen (`/_design` nur im Dev-Build) |
| Docker-Basis | `docker compose build && docker compose up -d && curl -fsS http://127.0.0.1:8080/api/v1/health && docker compose down` | nein (Images bauen braucht Registry-Zugriff) | grün (S51; Health `ok`, `data_dir_writable: true`) |

Altprojekt, nur Referenz: Die Legacy-Suite wurde am 2026-10-11 in einer **Kopie** ausgeführt.

```bash
node --test tests/*.test.js
```

Das Ergebnis und die Fehlerursachen stehen in [feature-parity.md §0.3](docs/feature-parity.md).

## Dokumentation

- [Vision](docs/vision.md)
- [Architektur](docs/architecture.md)
- [Feature-Parität](docs/feature-parity.md)
- [Backend-Roadmap](docs/roadmap/backend.md)
- [Frontend-Roadmap](docs/roadmap/frontend.md)
- [Session-Plan](docs/roadmap/sessions.md): eine Claude-Sitzung pro Session, S01–S51
- [Loop-Prompts pro Phase](docs/roadmap/prompts.md): Startprompts für neue Claude-Sitzungen
- [Fortschritt](docs/progress.md): Übergabeprotokoll zwischen den Sitzungen
- [Backlog](docs/backlog.md): offene Punkte für Iterationen nach der Parität (Vereinfachungen, neue Funktionen, Verschobenes)
- Projektregeln: [AGENTS.md](AGENTS.md), [backend/AGENTS.md](backend/AGENTS.md), [frontend/AGENTS.md](frontend/AGENTS.md)

## Bekannte Einschränkungen

**Projektstand**

- Die Oberfläche deckt neues Spiel, Abenteuer, Charakterbogen, Inventar, Quests und die großen Systeme ab (F3–F6: Karten, Gruppe, Fraktionen, Handel, Crafting, Module, Zauber, Kampf, Weltprofile, Neuigkeiten). Seit F7 (S47, S48) gibt es auch Story-Werkzeuge, Spielleiter-Oberfläche, Bilder und das Kontextmenü der Karte; Bilder sind nur mit der Fake-KI (1×1-PNG) getestet, ein echter Bild-Provider braucht Freigabe (S51). Tooltips stehen an Namen in der Szene, nicht im Erzähltext. „Gerüchte“ sind das bei der Rückkehr an einen Ort Gehörte; ein eigenes Gerüchtesystem gibt es nicht, auch nicht im Altprojekt (dort nur als Seeds der Zufallsereignisse, migriert mit FP-018). Der Handelsdialog zeigt keine eigenen Summen, nur Stückpreise und die Abrechnung des Backends. Wurfkarten und Änderungen zeigt die Ansicht für die letzten 50 Züge (auch nach dem Neuladen); Züge aus der Zeit vor S50 haben keine Verknüpfung zum Verlauf und zeigen keine Karte. Die UI-Suiten laufen offline mit Fake-KI; in S51 wurde der Spielfluss zusätzlich im Browser mit echter KI im Container gespielt (Quest-Angebot, Zug, Bewegung, Speichern, Weiterspielen nach Neustart). Mit `z-ai/glm-5.3-flash` startete am 2026-10-20 kein neues Spiel (leere Antworten, Schemaverletzungen); empfohlen ist `nvidia/nemotron-3-ultra-550b-a55b` ([Provider-Notizen](docs/ai-provider-notes.md)).
- Ein Zug braucht 3 KI-Aufrufe, ein neues Spiel 4 (mit neuen Fraktionen 5), das Betreten eines unerkundeten Orts 1, einer unerkundeten Region 2. Mit dem B4-Testmodell (22–78 s pro Aufruf) dauert ein Zug also mehrere Minuten. Für `ollama/…` fragt LiteLLM beim Bau des Gateways (erster KI-Bedarf) den Modellserver. Der Import von LiteLLM dauert ca. 8 s.
- Ein Zug bewegt den Spieler nicht: Er liefert ein erkanntes Reiseziel als Vorschlag (`travel`), bewegt wird über `POST …/move`. Neue NPCs aus einem Zug sind zunächst schlicht; ein Hintergrundjob ergänzt ihre Werte (nur mit Hintergrundaufrufen). Schnellreise (`POST …/fast-travel`) bewegt in einem Schritt.
- Ein neues Spiel und das Betreten unerkundeter Orte dauern mit dem B4-Testmodell mehrere Minuten pro KI-Aufruf (Startregion: 227 s). Die Anfrage bleibt so lange offen; Den Fortschritt zeigt `GET /api/v1/progress/{id}/events`, wenn die Anfrage eine `progress_id` trägt (TI-14).
- Kampagnenregeln sind pro Kampagne editierbar (`PUT …/rules`); der Spielleitermodus wird dort geschaltet. Er schützt vor versehentlichem Schummeln, nicht vor Angriffen (lokale Einzelnutzung).
- Bilder gibt es nur mit einem in `AI_ROUTES.image` gerouteten Provider; ein beim Neustart laufender Bildjob endet als `interrupted` und wird neu angefordert. Uploads werden als Rohdaten gesendet (kein `multipart`).
- Sprachlisten (Slopwords, Namen, Tropen) gibt es auf Englisch und Deutsch; in anderen Kampagnensprachen sind diese Detektoren aus (Warnung im Log).
- Die B6- bis B8-Prompts (`npc_progression`, `npc_details`, Fahrzeuge in der Regionsgenerierung, Jahreszeiten im Kalender) sind seit S51 mit `nvidia/nemotron-3-ultra-550b-a55b` per Smoke-Test bestätigt. Ein Zug kann bis zu 6 KI-Aufrufe brauchen (Budget `AI_MAX_CALLS_PER_TURN`), dazu höchstens 2 Hintergrundaufrufe (abschaltbar). Jeder Aufruf hat bis zu 3 Reparaturversuche (wie Legacy, seit S51); im ungünstigsten Fall stellt ein Aufruf also 4 Anfragen an den Provider.
- Die Abenteuer-Ansicht erreicht das LCP-Budget von 2,5 s im Lighthouse-Desktop-Profil (0,7 s), im simulierten Mobilprofil über langsames 4G nicht (3,3 s); beobachtet lokal rund 0,3 s. Entscheidung des Nutzers (2026-10-20): Das LCP-Budget gilt für das Desktop-Profil; der Mobilwert wird nur berichtet.
- Anfragekörper sind auf 16 MiB begrenzt (angegebene Länge); Uploads auf 10 MiB.
- Hängt `docker build` bei „load metadata for docker.io/library/python:3.12-slim“, liegt es am Registry-Proxy von Docker Desktop (in S49 einmal aufgetreten, danach nicht mehr reproduzierbar): `docker pull python:3.12-slim` einzeln ausführen oder Docker Desktop neu starten.
- Persistenz: genau ein Backend-Prozess pro Datenverzeichnis (Lock pro Kampagne im Prozess, kein Datei-Lock). Ein zweiter gleichzeitiger Schreiber bekommt 409.
- Der Papierkorb (`trash/`) wird nie geleert, weder automatisch noch per UI (Entscheidung, 2026-10-19); wer Platz braucht, löscht `DATA_DIR/trash` selbst. Aus der Rotation gefallene Snapshots landen ebenfalls dort.

**Lücken in der Analysegrundlage**

- Es gibt keine Nutzer-Spielstände (F-01). Das Datenmodell wird aus dem Code und 28 Test-Spielständen abgeleitet.
- Der Code der Mods für Module, Implantate und Zauber fehlt in dieser Kopie. Die Funktionen werden nach Doku, Spezifikationen und den zwei vorhandenen Hilfsklassen neu gebaut (FP-180 bis FP-182); Details können vom Original abweichen.

**Altprojekt**

- Das Altprojekt hat belegte Sicherheitslücken: Prozessausführung über die API, Anzeige des API-Keys, Betrieb ohne Authentifizierung auf `0.0.0.0`. Es sollte bis zur Ablösung **nicht** in einem fremden Netzwerk laufen. Details: [Architektur §12](docs/architecture.md#12-sicherheitskonzept).

**Zielanwendung**

- Die Zielanwendung ist für **eine** lokale Person und **einen** Backend-Prozess ausgelegt. Konten und SQL sind nur vorbereitet.

## Entscheidungen

Stand 2026-10-11. Die getroffenen Entscheidungen sind in alle Dokumente eingearbeitet.

| ID | Thema | Entscheidung | Folgen |
|---|---|---|---|
| E-02 | KI-Anbieter | **Entschieden (Nutzer):** Alle Anbieter sind erlaubt, auch selbstgehostete. Das „Verbot lokaler Inferenz“ war ein Versehen. | Ollama, vLLM, llama.cpp-Server, LM Studio usw. per `AI_PROVIDERS`. Die App startet oder verwaltet aber keine Modellserver (Sicherheit). CLI-Bridges bleiben ausgeschlossen. TinyBrain und LiveDeslop sind von „ausgeschlossen“ bzw. „zurückgestellt ohne Perspektive“ zu „später neu bewerten“ geworden. |
| E-04 | Legacy-Regelfehler | **Entschieden (Nutzer):** korrigieren. | BUG-01 bis BUG-14 werden behoben, z. B. DC „hard“ = `floor(20 + level * 1.2)` wie im Code-Default `utils/dc-formulas.js`. Dokumentation in `docs/rules.md` (B1). |
| E-04a | Eine Attributbonus-Formel (BUG-02) | **Entschieden (Nutzer, 2026-10-11):** `floor((value - 10) / 2)` für Proben, Kampf und Punktepools. | Bei Attribut 10 gibt es in Proben +0 statt +5 wie in Legacy; Proben werden schwerer. Konfigurierbar über `CharacterRules.attribute_modifier`. `docs/rules.md` §6. |
| F-01 | Bestehende Spielstände | **Entschieden (Nutzer):** Es gibt keine. Das Datenmodell wird abgeleitet und verbessert. | Kein produktiver Import. Die 28 Legacy-Spielstände dienen als Testkorpus (TI-12). Mitgelieferte Startprofile und eine Demo-Kampagne (NF-13). |
| F-02 | Module, Implantate, Zauber | **Entschieden (Nutzer):** gehören zum Spiel. | Werden als Kernfunktionen FP-180 bis FP-182 nach der Legacy-Doku gebaut, ohne Plugin-API (ADR-15). |
| F-03 | Git und Altprojekt | **Entschieden (Nutzer):** Das Altprojekt wird als Vorlage mit eingecheckt und heißt jetzt `legacy/` (vorher `ai_rpg/`). Den ersten Commit legt der Nutzer an. | `legacy/` ist nicht ignoriert (ca. 137 MB, davon 107 MB Test-Fixtures). Achtung: `legacy/.gitignore` gilt weiter und schließt darin u. a. `mods/*` und `new-game-settings/*` aus. Diese Teile landen also nicht im Repo, bleiben aber lokal erhalten. |
| F-04 | Sprache | **Entschieden (Nutzer):** UI auf Englisch, Deutsch per i18n. Die Erzählung ist mehrsprachig, dabei werden sprachspezifische Formate beachtet. | NF-12, TI-15, ADR-14, Architektur §7.6: Strukturierte Daten bleiben sprachneutral (Minuten, Indizes, ISO 8601, Enums), kein Parsen lokalisierter Texte. Sprachlisten (Slopwords usw.) gibt es pro Sprache. |
| F-05 | Themes je Setting | **Entschieden (Nutzer, 2026-10-18):** Das Aussehen folgt der Welt. Erste Themes `fantasy`, `cyberpunk` und `journal` („Tagebuch“), zentral umschaltbar wie Dark/Light-Mode; neue Themes ergänzt oder entfernt die Entwicklung, ein Editor für Spieler ist nicht vorgesehen. | NF-15, Architektur §6.1: semantische Tokens, `data-theme`, ein Ordner pro Theme, Effekt-Varianten (Erzählung, Würfel, Hervorhebung), Theme-ID im Weltprofil (S18), generischer Kontrast- und axe-Test je Theme. |
| E-01 | Neubau nach Verhalten statt Code-Portierung | Default (keine Einwände): ja | ADR-01 |
| E-03 | Bildgenerierung | Default: P2 über API- oder selbstgehostete Provider via LiteLLM; ComfyUI zurückgestellt | FP-130 bis FP-134 |
| E-05 | TinyBrain | Default: zurückgestellt; Neubewertung nach B4/B6 mit Messdaten kleiner Modelle | FP-122 |
| E-06 | JSON statt XML für KI-Ausgaben | Default: ja | ADR-04 |
| F-06 | Spielleiter-Werkzeuge (bis 2026-10-18 als F-05 geführt; F-05 ist seitdem „Themes je Setting“) | Default: Schalter „Spielleitermodus“ pro Kampagne, standardmäßig aus | FP-007, FP-010, FP-162 |
