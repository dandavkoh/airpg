# AI RPG – Migration zu FastAPI + React

Ein Solo-Tabletop-Rollenspiel mit KI-Spielleitung. Es spielt in beliebigen Welten, löst Aktionen mit echten Regeln und Würfeln auf und hält einen dauerhaften Weltzustand. Dieses Repository überführt das bestehende Node.js-Projekt (`legacy/`) in eine modulare Architektur: **Python/FastAPI-Backend**, **React/TypeScript-Frontend** und **Docker**.

Produktvision: [docs/vision.md](docs/vision.md)

## Status

> **Stand 2026-10-12: Planung freigegeben, Backend-Phasen B0 (S01), B1 (S02–S04), B2 (Spielzustand und Persistenz, S05–S07) und B3 (KI-Gateway, S08–S09) abgeschlossen.**
> Das Backend-Gerüst läuft (Health-Endpunkt, Fehlerformat, JSON-Logging, Tests, Dockerfile). Es enthält die reinen Regeln aus B1, das vollständige Spielzustandsmodell `GameState` ([docs/data-model.md](docs/data-model.md)) und die Dateipersistenz (atomares Speichern, Snapshots, Papierkorb, Migrationen) sowie das KI-Gateway über LiteLLM (Fallback, Retries, Budget, strukturierte Ausgaben mit Reparatur-Retry, Jinja2-Prompts, `/api/v1/ai/health`). Das Gateway ist offline getestet und in B4 per Smoke-Test gegen einen echten Provider bestätigt; noch kein Spielablauf nutzt es. Es gibt noch **keine** Spiel-API. `frontend/` enthält nur Regeldateien. Befehle für Frontend und Docker Compose sind **geplant** und **noch nicht getestet**.

| Bereich | Stand |
|---|---|
| Altprojekt `legacy/` | vorhanden und unverändert; Legacy-Tests: 2235 von 2290 grün (Lauf in einer Scratch-Kopie) |
| Feature-Inventar | erstellt: 149 Funktionen (FP-001 bis FP-182, nicht lückenlos nummeriert; FP-180 bis FP-182 nach Legacy-Doku rekonstruiert), dazu EX, TI, NF und BUG ([feature-parity.md](docs/feature-parity.md)) |
| Architektur und Roadmaps | erstellt, Entscheidungen eingearbeitet, freigegeben |
| Backend | B0 (Gerüst), B1 (Domänenkern), B2 (Spielzustand, Persistenz, Legacy-Testkorpus 28/28), B3 (KI-Gateway, offline) fertig. `uv run pytest` 443 grün |
| Frontend | nicht begonnen |
| Docker | nur `backend/Dockerfile` (baut, `/health` im Container 200); Compose folgt in Phase I |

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
├── legacy/                 Altprojekt (Node.js, Upstream: envy-ai/ai_rpg) – Vorlage, wird NICHT verändert
├── backend/                geplant: FastAPI-Backend   (aktuell nur AGENTS.md)
├── frontend/               geplant: React-Frontend    (aktuell nur AGENTS.md)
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

## Lokale Entwicklung (geplant)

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

Das Frontend läuft dann unter http://localhost:5173 und leitet `/api` an das Backend weiter.

## Docker (geplant)

Ab Phase I, noch nicht vorhanden:

| Zweck | Befehl |
|---|---|
| Bauen und starten | `docker compose up -d --build` |
| App im Browser | `http://127.0.0.1:8080` |
| Logs | `docker compose logs -f backend` |
| Stoppen | `docker compose down` (Daten bleiben im Volume `ai_rpg_data`) |
| Tests im Container | `docker compose run --rm backend uv run pytest` |
| Entwicklung mit Hot-Reload | `docker compose -f compose.yaml -f compose.dev.yaml up` |

Backup und Wiederherstellung:

| Zweck | Befehl |
|---|---|
| Backup | `docker run --rm -v ai_rpg_data:/data -v "$PWD":/backup alpine tar czf /backup/ai_rpg_data-$(date +%F).tgz /data` |
| Wiederherstellung | `docker run --rm -v ai_rpg_data:/data -v "$PWD":/backup alpine sh -c "cd / && tar xzf /backup/<datei>.tgz"` |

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

- Ohne API-Key startet die Anwendung trotzdem. Die UI zeigt dann „KI nicht konfiguriert“, bestehende Kampagnen lassen sich ansehen.
- Der Port ist standardmäßig nur an `127.0.0.1` gebunden. Es gibt noch keine Authentifizierung, die Anwendung ist für lokale Einzelnutzung gedacht.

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
| `AI_BACKGROUND_ENABLED` | Hintergrundprompts (Zusammenfassungen, Plot) | `true` |
| `AI_DEBUG_LOG_PROMPTS` | Volltext-Prompts in `DATA_DIR/debug/`, nur lokal | `false` |
| `RUN_EXTERNAL_AI_TESTS` | aktiviert die externen Smoke-Tests | `0` |

## Provider-Konfiguration (Beispiel OpenRouter)

Jeder Eintrag in `AI_PROVIDERS` trägt seinen Key selbst im Feld `api_key` (optional). Es gibt keine Key-Variablen pro Anbieter und keine Sonderregeln für einzelne Provider. Die Log-Redaktion kennt die Keys aus `AI_PROVIDERS` und maskiert sie überall.

```dotenv
AI_PROVIDERS=[{"name":"openrouter","model":"openrouter/google/gemma-4-31b-it:free","api_base":"https://openrouter.ai/api/v1","api_key":"<dein-key>"}]
```

- **Weitere Provider:** zusätzliche Einträge in der Liste. Die Reihenfolge ist zugleich die Fallback-Reihenfolge. Jeder von LiteLLM unterstützte Anbieter ist möglich.
- **Selbstgehostet** (z. B. Ollama auf dem Host, Zugriff aus Docker): `{"name":"local","model":"ollama/qwen2.5:14b","api_base":"http://host.docker.internal:11434"}`. Ein Key ist nicht nötig. Der Modellserver muss separat laufen.
- **Kompatibilität:** Ein Eintrag mit `"api_key"` direkt im JSON wird akzeptiert, ist aber nicht empfohlen.
- **Testmodell (A-04):** In B4 (S10) wurde das Testmodell auf `z-ai/glm-5.3-flash` über NVIDIA gewechselt (das OpenRouter-Gratis-Modell war rate-limitiert) und per Smoke-Test bestätigt; hohe Latenz (22–78 s pro Aufruf), siehe [docs/ai-provider-notes.md](docs/ai-provider-notes.md).

> ℹ️ **Lokaler Dev-Key:** Der OpenRouter-Dev-Key ist bereits in der lokalen `.env` eingetragen (Entscheidung des Nutzers, 2026-10-11). `.env` ist durch `.gitignore` ausgeschlossen. Der Key steht in keiner anderen Datei und darf auch künftig nur in `.env` stehen.

## Tests

| Was | Befehl | Netz? | Stand |
|---|---|---|---|
| Backend, alles offline | `cd backend && uv run pytest` | nein (DNS und Verbindungen gesperrt; jeder Versuch lässt den Test scheitern) | 443 grün (S09), davon 59 im Legacy-Testkorpus (liest `legacy/tests/…` nur lesend) |
| Backend, Lint und Typen | `cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy app` | nein | grün (S09) |
| Externe KI-Smoke-Tests | `RUN_EXTERNAL_AI_TESTS=1 uv run pytest -m external_ai` | **ja**, konfigurierter Provider, ggf. Kosten | grün (S10, `z-ai/glm-5.3-flash`: 6 bestanden), siehe [docs/ai-provider-notes.md](docs/ai-provider-notes.md) |
| Frontend | `cd frontend && npm test && npm run typecheck && npm run lint` | nein | geplant |
| End-to-End | `cd frontend && npm run test:e2e` (gegen Docker mit Fake-KI) | nein | geplant |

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
- Projektregeln: [AGENTS.md](AGENTS.md), [backend/AGENTS.md](backend/AGENTS.md), [frontend/AGENTS.md](frontend/AGENTS.md)

## Bekannte Einschränkungen

**Projektstand**

- Die neue Anwendung ist noch nicht spielbar. Es existieren das Backend-Gerüst (B0), der reine Domänenkern aus B1 (Regeln und Charaktere; [docs/rules.md](docs/rules.md)) sowie Spielzustand und Persistenz aus B2 ([docs/data-model.md](docs/data-model.md)), aber noch keine Spiel-API.
- KI: Gegen einen echten Provider nur per Smoke-Test geprüft (B4). Das Testmodell braucht 22–78 s pro Aufruf; im Stream fehlt die Token-Zählung (B5). Für `ollama/…` fragt LiteLLM beim ersten Aufruf den Modellserver unter seiner Standardadresse nach den Fähigkeiten. Der Import von LiteLLM dauert ca. 8 s.
- Persistenz: genau ein Backend-Prozess pro Datenverzeichnis (kein Datei-Lock). Die Sperre pro Kampagne folgt mit dem Zugdienst (B5); bis dahin erkennt `expected_version` überlappende Schreiber.
- Der Papierkorb (`trash/`) wird nie automatisch geleert; aus der Rotation gefallene Snapshots landen ebenfalls dort.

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
| E-01 | Neubau nach Verhalten statt Code-Portierung | Default (keine Einwände): ja | ADR-01 |
| E-03 | Bildgenerierung | Default: P2 über API- oder selbstgehostete Provider via LiteLLM; ComfyUI zurückgestellt | FP-130 bis FP-134 |
| E-05 | TinyBrain | Default: zurückgestellt; Neubewertung nach B4/B6 mit Messdaten kleiner Modelle | FP-122 |
| E-06 | JSON statt XML für KI-Ausgaben | Default: ja | ADR-04 |
| F-05 | Spielleiter-Werkzeuge | Default: Schalter „Spielleitermodus“ pro Kampagne, standardmäßig aus | FP-007, FP-010, FP-162 |
