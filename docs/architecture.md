# Architektur

> Stand der Anwendung, wie sie gebaut ist. Spielregeln: [rules.md](rules.md). Datenmodell: [data-model.md](data-model.md). Produkt: [vision.md](vision.md).

## 1. Überblick

```mermaid
flowchart LR
  subgraph Browser
    UI[React + TS + Vite<br/>TanStack Query · Tailwind]
  end
  subgraph frontend-Container
    NG[nginx<br/>statisches Build + Reverse Proxy]
  end
  subgraph backend-Container
    API[FastAPI-Router /api/v1]
    APP[Anwendungsdienste<br/>TurnService, CampaignService …]
    DOM[Domäne<br/>reine Python-Regeln, Pydantic-Modelle]
    AIG[AI-Gateway<br/>LiteLLM · Prompts · Schemas]
    REP[Repository<br/>JSON-Dateien, atomar]
  end
  UI -- JSON + SSE --> NG --> API
  API --> APP --> DOM
  APP --> AIG --> EXT[(KI-Provider<br/>extern oder selbstgehostet)]
  APP --> REP --> VOL[(Volume /data)]
```

Leitregeln:

- **Das Backend ist autoritativ.** Das Frontend zeigt an und erfasst Eingaben. Es berechnet keine Würfe, Werte oder Zustandsübergänge.
- **Die KI schlägt vor, die Domäne entscheidet** (§7.4).
- **Ein Zug wirkt atomar.** Entweder werden alle validierten Änderungen eines Zuges übernommen und gespeichert oder keine.
- **Abhängigkeiten zeigen nach innen:** `api → application → domain`, dazu `ai` und `persistence`. `domain` importiert weder FastAPI noch LiteLLM noch das Dateisystem (Test `test_domain_does_not_import_io_or_frameworks`).

## 2. Architekturentscheidungen

| # | Entscheidung | Begründung | Verworfen |
|---|---|---|---|
| ADR-01 | **FastAPI + Pydantic v2.** | OpenAPI-Vertrag; Pydantic validiert API-Eingaben und KI-Ausgaben mit demselben Werkzeug. | – |
| ADR-02 | **LiteLLM als einzige Provider-Schicht** (Python-SDK), kein Proxy-Container. | Ein Modellstring pro Anbieter, Retries und Timeouts eingebaut, kein zusätzlicher Dienst. | LiteLLM-Proxy: zusätzlicher Container ohne Mehrwert für eine Einzelinstanz. |
| ADR-03 | **JSON als KI-Ausgabeformat** für strukturierte Teile; Prosa bleibt Freitext. | Pydantic-Validierung, `response_format` wo der Provider es kann, einheitliche Reparatur-Retries. | XML: eigener Parser, Schema doppelt gepflegt. |
| ADR-04 | **Prompt-Templates mit Jinja2.** | Bewährt, `StrictUndefined`, Snapshot-Tests. | – |
| ADR-05 | **Dateibasierte Persistenz:** eine atomar geschriebene `state.json` pro Kampagne plus rotierende Snapshots. | Atomarität ohne Mehrdatei-Koordination; Spielstände bis einige MB sind in Millisekunden geschrieben; Undo wird einfach. | SQLite: später über das Repository-Protokoll (§8.5). |
| ADR-06 | **Repository-Protokoll** (`CampaignRepository`) mit genau einer Implementierung (JSON). | SQL-Austauschbarkeit ohne ORM. | ORM jetzt: verfrüht. |
| ADR-07 | **SSE statt WebSocket** für Zugfortschritt und Erzähl-Streaming. | Datenfluss ist einseitig; Rückfragen sind Zugzustand plus REST; SSE läuft durch nginx. | WebSocket: bidirektional nicht nötig, Origin- und Auth-Fragen aufwendiger. |
| ADR-08 | **TanStack Query** für Serverzustand, React-State für UI-Zustand, kein globaler Store. | Keine zweite Kopie des autoritativen Zustands. | Redux/Zustand. |
| ADR-09 | **TS-Typen aus OpenAPI generieren** (`openapi-typescript`). | Ein Vertrag, keine Drift. | Handgeschriebene Typen. |
| ADR-10 | **Zwei Container:** `backend` (uvicorn) und `frontend` (nginx mit Build und Proxy). | Secrets nur im Backend-Container, ein Port nach außen. | Ein Container. |
| ADR-11 | **Keine Plugin-API.** Module, Implantate und Zauber sind normale Domänenmodule. | Kein Code-Laden zur Laufzeit. | Hook-Registry. |
| ADR-12 | **Seed-RNG pro Kampagne**, jeder Wurf im Zugprotokoll. | Reproduzierbare Tests und nachvollziehbare Ergebnisse. | `random` ohne Seed. |
| ADR-13 | **Sprachneutraler Kern, mehrsprachige Oberfläche** (§7.6). | Freitext-Parser brechen in anderen Sprachen. | Freitext parsen. |

## 3. Technologien

### Backend

- **Python 3.12**, **FastAPI**, **uvicorn**.
- **Pydantic v2** und **pydantic-settings** (Konfiguration aus der Umgebung).
- **LiteLLM** (exakt gepinnt; Versionssprünge nur mit erneutem Lauf der Gateway-Tests) und **Jinja2** (gepinnt).
- **PyYAML** für die mitgelieferten Definitionen.
- stdlib `logging` mit eigenem JSON-Formatter.
- Paketverwaltung **uv** mit Lockfile.
- Entwicklung: **pytest** mit `httpx` (`ASGITransport`) und dem anyio-Plugin, **pytest-cov**, **ruff**, **mypy** (strict), **debugpy** (Debugger, auch im Dev-Container).

### Frontend

- **React 18**, **TypeScript 5.9** (strict), **Vite**, **Tailwind CSS 4** (CSS-first über `@tailwindcss/vite`).
- **TanStack Query**, **React Router 7**.
- **Radix UI Primitives** (Dialog, Tabs, Tooltip, Popover): Fokusfallen und Tastaturbedienung nicht selbst bauen.
- **Cytoscape** für Karten und Graphen, dynamisch geladen; jede Karte hat eine gleichwertige Liste.
- **i18next** / **react-i18next**; Datum und Zahl formatiert `Intl`.
- Schriften selbst gehostet über `@fontsource`, keine CDN-Abhängigkeit.
- Tests: **Vitest**, **Testing Library**, **MSW** (nur Tests), **Playwright** mit `@axe-core/playwright`; **Lighthouse** als Dev-Abhängigkeit.
- Node 24 (`frontend/.nvmrc`), Lockfile `package-lock.json`. TypeScript bleibt auf 5.9, weil `openapi-typescript` 7 `typescript@^5` verlangt.

### Bewusst nicht verwendet

ORM, Message-Broker, Celery, Redis (Hintergrundjobs sind `asyncio`-Tasks im Prozess), Formular-Bibliothek, State-Manager, Markdown-Renderer.

## 4. Backend-Struktur

```
backend/
  pyproject.toml, uv.lock, Dockerfile, openapi.json (Vertrag, Drift-Test)
  app/
    main.py            App-Factory, Router, Middleware (Origin-Prüfung, Größenlimit, Request-Log)
    core/              settings.py, errors.py (Problem Details), logging.py (JSON, Redaktion), progress.py (Fortschritt per SSE)
    api/v1/            Router je Bereich; nur HTTP <-> Anwendungsdienst
    application/       Use-Cases und Transaktionsgrenze: Lock → laden → Domäne → KI → prüfen → anwenden → speichern
                       turn_service, campaign_service, generation_service, crafting_service, barter_service,
                       background_jobs, npc_turns, combat_round, spellcasting, upkeep, game_master, story_tools, world_news, images …
    domain/            reine Fachlogik, keine I/O
      state.py         GameState-Aggregat mit Invarianten
      commands.py      alle erlaubten Zustandsänderungen und apply()
      encounter.py, initiative.py  Kampfmodelle (Angriffe, Initiativereihenfolge) und Initiative, Überraschung (Regeln §14.1)
      rules/           dice (Seed-RNG), checks, formulas, combat, progression, campaign (CampaignRules)
      characters/      actor, attributes, skills, abilities, needs, status_effects, dispositions, gear, inventory, spells
      world/           location, region, exits, routes, time, clock, calendar, weather, danger, vehicles, living
      items/           thing, rarity, barter, handling
      story/           quests, factions, trackers, mysteries, plot, lorebooks, history, slop, random_events
      defs/            mitgelieferte YAML-Definitionen, lang/<bcp47>/ für Sprachlisten
      content/         Startprofile (frontier-fantasy, salvage-station) und Standardkalender
    ai/
      gateway.py       AIGateway: complete_text / stream_text / complete_structured / generate_image
      providers.py     AI_PROVIDERS / AI_ROUTES parsen
      fake.py          FakeGateway (skriptbare Antworten, nur Tests)
      prompts/         Jinja2-Templates
      schemas/         Pydantic-Schemas der KI-Ausgaben
      proposals.py     Vorschlag → Inhaltsprüfung → Commands
      budget.py        Aufrufbudget pro Zug, Hintergrund-Lane
      context.py       Erzählkontext
    persistence/       repository.py (CampaignRepository, SettingsRepository), json_store.py, migrations.py, images.py
  tests/
    unit/ integration/ api/   offline, Fake-KI
    smoke/                    echte Provider, nur mit RUN_EXTERNAL_AI_TESTS=1
    legacy_fixtures/          Korpus großer Spielstände (nur lesend) als Stresstest des Datenmodells
    e2e_server.py             Backend mit Fake-KI für Playwright
    demo.py                   deterministische Demo-Kampagne
```

| Schicht | Darf | Darf nicht |
|---|---|---|
| `api` | Request-Schema validieren, genau einen Anwendungsdienst aufrufen, Fehler auf HTTP abbilden. | Regeln ausführen, Dateien lesen, KI aufrufen. |
| `application` | Abläufe orchestrieren, Transaktionsgrenze und Lock halten, KI und Repository aufrufen. | Regeln duplizieren. |
| `domain` | Berechnen, validieren, Commands auf `GameState` anwenden. | I/O, Zufall ohne übergebenen RNG, Uhrzeit ohne übergebene Clock. |
| `ai` | Prompts rendern, Modelle aufrufen, das **Format** prüfen. | Den Zustand ändern. Fachliche Prüfung liegt in `ai/proposals.py` mit Domänenregeln. |
| `persistence` | Atomar lesen und schreiben, migrieren. | Fachentscheidungen treffen. |

## 5. Frontend-Struktur

```
frontend/
  src/
    app/        Router, Provider (QueryClient, Theme, i18n), AppShell, Kampagnen-Layout, Dialoge
    api/        client.ts (fetch, Fehlerformat), schema.d.ts (generiert), sse.ts, queries/<bereich>.ts
    design/     Tokens, Tailwind-Theme, primitives/, forms/, effects/, game/ (Würfel, Seltenheit, Bedürfnisse …)
    themes/     ein Ordner pro Theme (fantasy, cyberpunk, journal) + index.ts (Registry)
    features/   adventure, campaigns, new-game, character, items, party, factions, quests, map,
                story, lorebooks, relationships, world-news, world-profiles, rules, game-master,
                stats, settings, diagnostics
    i18n/       Kataloge en und de
    lib/        reine Helfer (Formatierung, Spielzeit, Slash-Befehle, Ton)
    test/       Test-Setup, renderApp, MSW-Handler
  e2e/          Playwright-Specs
  scripts/      check-dist.mjs (keine Secrets, kein MSW im Bundle), lighthouse.mjs
```

| Zustand | Werkzeug | Beispiel |
|---|---|---|
| Serverzustand (autoritativ) | TanStack Query, Invalidierung nach Zug und Mutation | Charakter, Ort, Quests |
| Laufender Zug | SSE-Stream, endet mit `turn_completed` | Erzählung als Teiltext, Fortschritt |
| UI-Zustand | `useState`/`useReducer` | offener Dialog, aktiver Tab |
| Formulare | kontrollierte Komponenten, Fehler aus dem Backend-Fehlerformat | Neues Spiel |
| Präferenzen | `localStorage` | UI-Sprache, Standard-Theme, Theme pro Kampagne, Ton |

Die Bildschirme außer Kampagnenliste und Abenteuer werden bei Bedarf geladen (`lazy`).

### 5.1 Themes

- **Umschalten:** `data-theme="<id>"` am `<html>` wählt das Theme. Kein Theme-Code in Features.
- **Semantische Tokens:** Komponenten verwenden nur Rollen-Tokens (`--surface-*`, `--text-*`, `--accent-*`, Ergebnisgrade, Seltenheit, Schriftrollen, Radien, Bewegungsdauern). Pflicht-Tokens und Kontrast-Paare stehen in `src/design/tokens.ts`; `src/design/theme.css` verbindet Tailwind-Klassen mit den Tokens.
- **Ein Theme = ein Ordner** `src/themes/<id>/`: `tokens.css`, Schriften, Texturen, `theme.ts` (Manifest mit Namen je UI-Sprache und gewählten Effekt-Varianten). Die Registry `src/themes/index.ts` hat eine Zeile pro Theme.
- **Effekte** sind feste Varianten in `src/design/effects/` (Erzählung `ink`/`typewriter`/`message`, Würfel `dice-ink`/`dice-digital`/`dice-phone`, Hervorhebung `glow-arcane`/`glow-neon`/`marker`). Alle respektieren `prefers-reduced-motion`, verdecken nie Information und blockieren nie Eingaben.
- **Geprüft wird jedes registrierte Theme automatisch:** alle Pflicht-Tokens, Kontrast ≥ 4,5:1, axe ohne `serious`/`critical` (`e2e/design.spec.ts`, `e2e/quality.spec.ts`).
- **Welches Theme gilt:** Das Weltprofil trägt `ui_theme`; in einer Kampagne gilt es, der Spieler kann es pro Kampagne überschreiben. Außerhalb gilt das App-Standard-Theme (`fantasy`). Unbekannte IDs fallen still auf den Standard zurück.

## 6. Konfiguration

Alle Variablen gelten nur für das Backend (`app/core/settings.py`, liest `../.env` und `.env`). Übersicht: [README](../README.md#umgebungsvariablen).

## 7. KI

### 7.1 Provider

Provider-Konfiguration kommt **nur** aus Umgebungsvariablen. Sie wird nie über die API geschrieben und nie gespeichert.

```dotenv
AI_PROVIDERS=[{"name":"nvidia","model":"nvidia_nim/nvidia/nemotron-3-ultra-550b-a55b","api_base":"https://integrate.api.nvidia.com/v1","api_key":"<key>","stream":true}]
AI_ROUTES={"narration":"nvidia","image":null}
```

- Felder je Eintrag: `name` (eindeutig), `model` (LiteLLM-Modellstring), `api_base`, `api_key` (optional), `stream` (Pflicht), `timeout`, `max_concurrency`, `system_prompt_append`, `prefill`, `extra` (z. B. `temperature`). Unbekannte Felder sind ein Konfigurationsfehler.
- Die Reihenfolge ist die Fallback-Reihenfolge. `AI_ROUTES` ordnet Zwecken einen Provider zu; `null` schaltet einen Zweck ab (z. B. Bilder).
- **`stream: true`** streamt jeden Aufruf; die Zeitgrenze misst dann nur die Stille zwischen zwei Teilen der Antwort. `false` nur für Server ohne Streaming.
- Ein Fehler in `AI_PROVIDERS` beendet den Start nicht: `/api/v1/health` meldet `ai: "misconfigured"` mit Feldpfad, KI-Routen antworten 503 `ai_unavailable`.
- `AI_PROVIDERS` ist selbst ein Geheimnis: Die Log-Redaktion registriert beim Start jeden `api_key`. Ohne Key sendet das Gateway den Platzhalter `"none"`, damit LiteLLM nie auf Keys aus `os.environ` zurückgreift.
- Selbstgehostete Server (Ollama, vLLM, llama.cpp-Server, LM Studio) sind vollwertig. Aus Docker erreichbar über `http://host.docker.internal:<port>`. Die Anwendung startet keine Modellserver.

### 7.2 Schnittstelle

```python
class AIGateway(Protocol):
    async def complete_text(self, req: TextRequest) -> TextResult: ...
    async def stream_text(self, req: TextRequest) -> AsyncIterator[TextDelta | TextResult]: ...
    async def complete_structured(self, req: StructuredRequest[T]) -> StructuredResult[T]: ...
    async def generate_image(self, req: ImageRequest) -> ImageResult: ...
```

- `TextRequest`: `purpose` (für Routing und Budget), `messages`, `system`, `max_tokens`, `temperature`, `timeout`, `turn_id`.
- `StructuredRequest[T]`: zusätzlich `schema` (Pydantic-Modell), `repair_attempts` (Standard 3), `check` (Inhaltsprüfung, deren Fehler in die Reparatur gehen), `soft_check`.
- Ergebnisse: Text oder Modell, `usage`, `provider`, `model`, `latency_ms`, `attempts`.
- Fehler: `AIError` mit `AITimeout`, `AIRateLimited(retry_after)`, `AIUnavailable`, `AIModelNotFound`, `AIEmptyResponse`, `AIInvalidOutput(errors)`, `AICancelled`; abgebildet auf Problem Details, `detail` nennt nie Text des Providers.
- Zwei Implementierungen: `LiteLLMGateway` und `FakeGateway` (Tests).

### 7.3 Fehler, Retries, Kosten

- **Transport-Retries** (Verbindung, 429, 5xx, Timeout): `AI_MAX_RETRIES` pro Provider mit Backoff und `Retry-After`, danach der nächste Provider der Liste (unter dessen `max_concurrency`).
- **Format-Retries** (leer, kein JSON, Schemafehler, Inhaltsprüfung): bis zu `repair_attempts` (3) Wiederholungen mit der Fehlerliste als Feedback, danach `AIInvalidOutput`. Eine leere Antwort wird einmal unverändert neu gestellt, ohne einen Reparaturversuch zu verbrauchen. Was beim Anwenden abgelehnt würde (z. B. unbekannte Attribute an generierten Dingen, `thing_problems`), prüft die Inhaltsprüfung vorher.
- **Kein Retry nach dem Commit.** Zug-IDs sind idempotent: Ein erneutes `POST` mit derselben `client_turn_id` liefert das gespeicherte Ergebnis.
- **Budget** (`ai/budget.py`): höchstens `AI_MAX_CALLS_PER_TURN` Gateway-Aufrufe pro Zug (ein Aufruf kann mit Reparaturen bis zu 4 Anfragen an den Provider stellen); Hintergrundprompts nur mit `AI_BACKGROUND_ENABLED` und freier Kapazität. Ist das Budget erschöpft, wird ein optionaler Schritt übersprungen und protokolliert.
- **Streaming:** Erzähl-Deltas gehen als SSE an den Client. Bricht der Stream ab, wird der Zug nicht übernommen und als `failed` gemeldet.
- **Modellfähigkeiten werden nicht vorausgesetzt.** `response_format` nur, wenn `litellm.supports_response_schema` zutrifft (einmal pro Provider geprüft); sonst steht das Schema im Prompt und der Parser extrahiert den JSON-Block tolerant. Native Tool-Calls werden nicht benutzt.

### 7.4 Zugablauf

Ein Zug braucht im Normalfall **3 Aufrufe**: deuten, erzählen, Änderungen extrahieren.

```mermaid
sequenceDiagram
  participant C as Client
  participant A as API /turns
  participant T as TurnService
  participant D as Domäne
  participant G as AIGateway
  participant R as Repository
  C->>A: POST turns {client_turn_id, text}
  A->>T: run_turn (Lock je Kampagne)
  T->>R: load(state)
  T->>G: complete_structured(Intent)
  T->>D: resolve_check(intent, rng)
  T->>G: stream_text(Erzählung mit Ergebnis)
  T->>G: complete_structured(ProposedChanges)
  T->>D: validate(proposals) → Commands
  D-->>T: angewandte und verworfene Änderungen (mit Grund)
  T->>R: save(state) atomar
  T-->>C: turn_completed {narration, applied, rejected, rolls}
```

Greift der Spieler einen Kampf an, wird vorher die Initiative gewürfelt (`combat_round.begin`). Sind Gegner schneller, handeln nur sie (NPC-Plan und -Erzählung) und der Zug endet ohne Aktion des Spielers (`outpaced`). Im laufenden Kampf handeln im NPC-Abschnitt alle bis zum nächsten Zug des Spielers in Initiativereihenfolge, ein Plan- und ein Erzählaufruf für alle (Regeln §14.1). Danach folgen bei Bedarf NPC-Züge, fällige Ereignisse und Upkeep (Quests, Ruf) und, nach dem Commit, Hintergrundjobs.

Jeder `ProposedChange` wird geprüft: Parsen gegen eine diskriminierte Union → Referenzen (IDs existieren, sind sichtbar) → Fachregeln (XP höchstens `max_xp_per_event`, Umstandsmodifikatoren ±5 je Eintrag und ±10 gesamt, Zeit höchstens `max_minutes_per_turn`, Bedürfnisse nur in Stufen, Disposition nur um `typical_step`, Mengen bleiben erhalten) → Commands → Anwendung auf eine Kopie → Speichern. Ein Vorschlag, der im selben Stapel genau so schon vorkam, wird als `duplicate` verworfen (sonst wirkte er doppelt). Eine neue Figur (`npc_appear`) mit einem Namen, den schon eine Figur trägt (Groß-/Kleinschreibung und Leerraum egal), wird ebenfalls als `duplicate` verworfen, auf jedem Weg: Zug, Ereignis, Offscreen-Aktivität. Verworfene Vorschläge landen mit Grund im Zugprotokoll. Der Kreativmodus (Präfix `!`) hebt Plausibilitäts- und Probenpflicht auf, nicht die Validierung.

### 7.5 Prompts

- Templates unter `app/ai/prompts/` (`system.j2`, `base_context.j2` mit Aufgaben unter `tasks/`), Jinja2 mit `StrictUndefined`.
- Jeder Prompt hat einen `purpose` und einen Snapshot-Test (`tests/unit/ai/snapshots/`, neu erzeugt mit `uv run python -m tests.unit.ai.test_prompts`).
- Das JSON-Schema einer strukturierten Antwort hängt das Gateway an; Templates enthalten es nicht.
- Bausteine des Kontexts: Setting, gesperrte Tropen, Prompt-Hinweise des Spielers, Lorebook-Einträge, Tracker.

### 7.6 Sprache und sprachneutrale Daten

- Jede Kampagne und jedes Weltprofil hat `language` (BCP-47). Erzählung, Namen und Beschreibungen kommen in dieser Sprache.
- Strukturierte Felder sind sprachneutral: Zahlen als JSON-Zahlen, Dauern in ganzen Minuten, Spielzeit als `{day_index, minute}`, Zeitstempel ISO 8601 UTC, Kategorien als englische Enum-Schlüssel, Verweise per ID (Namen werden mit Aliasen aufgelöst, Mehrdeutiges abgelehnt).
- Pydantic validiert strikt; „1.000“ oder „2 Stunden“ lösen die Reparatur aus. Der Code parst nie Freitext.
- Kalendernamen sind Weltdaten in der Kampagnensprache, gerechnet wird mit Indizes. Echte Daten formatiert das Frontend mit `Intl`.
- Sprachlisten (Slopwords, N-Gramme, gesperrte Namen und Tropen) liegen unter `defs/lang/<code>/` (en, de). Fehlt eine Liste, bleibt der Detektor aus (Warnung im Log).
- UI-Sprache und Erzählsprache sind unabhängig.

### 7.7 Modellfähigkeiten prüfen

Opt-in-Smoke-Tests (`backend/tests/smoke`, Marker `external_ai`) laufen nur mit `RUN_EXTERNAL_AI_TESTS=1` aus der Prozessumgebung (nie aus `.env`) gegen den ersten Eintrag in `AI_PROVIDERS`. Gemessene Ergebnisse: [ai-provider-notes.md](ai-provider-notes.md).

## 8. Persistenz

### 8.1 Datenverzeichnis

`DATA_DIR`, im Container `/data` (Volume `ai_rpg_data`).

```
campaigns/<id>/
  campaign.json                         Metadaten: id, name, owner_id, Zeitstempel, schema_version, Version
  state.json                            gesamter Spielzustand, atomar geschrieben
  snapshots/<seq>-t<zug>-<grund>.json   Autosave, manuell, vor Migration, vor Wiederherstellung (rotierend, Standard 20)
  turns/<turn_id>.json                  Zugprotokoll (Würfe, Änderungen, KI-Metadaten ohne Prompts)
world-profiles/<id>.json                eigene Weltprofile
images/                                 Bilder und Bildjobs
trash/campaigns/<id>-<zeit>/            gelöschte Kampagnen
trash/snapshots/<id>/                   aus der Rotation gefallene Snapshots
```

### 8.2 Schreiben und Lesen

- **Atomar:** temporäre Datei im selben Verzeichnis → `fsync` → `os.replace` → `fsync` des Verzeichnisses.
- **Ein Schreiber pro Kampagne** über einen `asyncio.Lock` im Prozess; genau ein Backend-Prozess pro Datenverzeichnis. Ein zweiter gleichzeitiger Schreiber bekommt 409.
- **Snapshots** vor Zügen (Autosave), vor jeder Migration und vor jeder Wiederherstellung (`pre-restore`, damit sie umkehrbar ist). Nichts wird hart gelöscht.
- **Pfade** nur aus `DATA_DIR` und validierten IDs (`^[a-z0-9][a-z0-9-]{0,63}$`), geprüft mit `resolve().is_relative_to(DATA_DIR)`; Fuzzing-Test über alle Routen.
- **Lesen** immer strikt (`strict=True`). Vor jedem Schreiben wird der Zustand strikt zurückgelesen, inklusive Invarianten. Ungültige Dateien führen zu `campaign_corrupt` und werden nie automatisch repariert oder gelöscht.

### 8.3 Versionierung

`schema_version` ist eine Ganzzahl. `persistence/migrations.py` enthält eine lineare Kette; Migrationen laufen beim Laden auf einer Kopie, nach einem Snapshot, und haben je einen Test.

### 8.4 Startinhalte

Zwei Weltprofile (`frontier-fantasy`, `salvage-station`) und ein Standardkalender unter `app/domain/content/`; eine deterministische Demo-Kampagne erzeugt `uv run python -m tests.demo <dir>` mit der Fake-KI.

### 8.5 Später: SQL

`CampaignRepository`: `list_campaigns(owner_id)`, `create`, `load`, `save(id, state, expected_version)`, `snapshot`, `list_snapshots`, `restore`, `delete` (verschiebt in den Papierkorb). Eine SQL-Variante speichert `GameState` zunächst als JSON-Spalte; `expected_version` ist die optimistische Sperre.

## 9. API

### 9.1 Grundsätze

- Präfix `/api/v1`. `backend/openapi.json` ist der Vertrag (Drift-Test im Backend); `npm run generate:api` erzeugt daraus `frontend/src/api/schema.d.ts`, `npm run check:api` erkennt Drift.
- Additive Änderungen sind innerhalb von v1 erlaubt; ein Breaking Change bekäme `/api/v2`.
- **Fehlerformat** (RFC 9457, erweitert): `{"type","title","status","code","detail","errors":[{"loc","msg","type"}],"request_id"}`. Nie Stacktraces, Secrets oder Provider-URLs.
- Codes u. a.: `validation_error`, `not_found`, `conflict`, `pending_choice`, `invalid_action`, `player_dead`, `ai_unavailable`, `ai_invalid_output`, `ai_rate_limited`, `campaign_corrupt`, `budget_exceeded`, `game_master_mode_required`, `origin_not_allowed`, `payload_too_large`, `upload_too_large`, `unsupported_media`, `images_disabled`, `cancelled`, `internal_error`.

| Status | Bedeutung |
|---|---|
| 200 / 201 / 204 | Erfolg |
| 202 | Zug angenommen, Ergebnis per SSE |
| 403 | Origin nicht erlaubt, Spielleitermodus nötig |
| 404 | nicht gefunden |
| 409 | Konflikt, ausstehende Auswahl, Zug läuft |
| 413 / 415 | Körper zu groß, Medientyp |
| 422 | Validierung, Regelverstoß |
| 429 | lokales Budget |
| 503 | KI nicht verfügbar oder Bilder aus |

### 9.2 Endpunktgruppen

Alle Felder: Swagger unter `/api/v1/docs` oder `backend/openapi.json`.

| Gruppe | Endpunkte (Auswahl) |
|---|---|
| System | `GET /health`, `GET /ai/health` (Namen, Modelle, Routen, nie Keys), `GET /progress/{pid}/events` |
| Kampagnen | `GET/POST /campaigns` (POST = neues Spiel, `progress_id` optional), `GET/PATCH/DELETE /campaigns/{id}`, `…/snapshots`, `…/snapshots/{sid}/restore`, `…/export` |
| Zug | `POST …/turns` (202), `GET …/turns?limit=`, `GET …/turns/{tid}`, `GET …/turns/{tid}/events` (SSE), `POST …/turns/{tid}/input`, `POST …/turns/{tid}/cancel`, `POST …/action-suggestions` |
| Szene und Welt | `GET …/scene`, `…/locations/{lid}`, `…/regions/{rid}`, `…/map/region`, `…/map/world`, `POST …/move`, `…/fast-travel/preview`, `POST …/fast-travel`, `…/calendar`, `…/world-news` |
| Charaktere | `GET …/player`, `…/player/sheet`, `…/actors/{aid}`, `…/actors/{aid}/sheet`, Fertigkeiten, Fähigkeitswahl, Fähigkeit bearbeiten (`PUT …/player/abilities`), Fähigkeit hinzufügen und vergessen (`POST/DELETE …/player/abilities`), Zauber hinzufügen, bearbeiten und vergessen (`POST …/player/spells`, `PUT/DELETE …/player/spells/{id}`), wartenden Zauber beantworten (`POST …/player/spell-swap`), Statuseffekte (`POST …/player/status-effects`, `PUT/DELETE …/{id}`), Attributpunkt ausgeben (`POST …/player/attributes/{id}/increase`), Zurücksetzen (`POST …/player/{points,abilities,spells}/reset`), Gruppe, Fraktionen und Ruf, Prompt-Hinweise |
| Gegenstände | `GET …/things/{tid}`, öffnen, bewegen, teilen, zusammenführen, Module, Implantate, `POST …/craft`, Handel (`…/npcs/{aid}/trade`, feilschen, abschließen), Währung |
| Story | Quests und Angebote, Tracker, `…/story/{scenes,scheduled,mysteries,plot}`, Lorebooks, `…/relationships` |
| Weltprofile | `GET/POST/PUT/DELETE /world-profiles…`, Kalender, `…/character-check`, KI-Entwurf eines Abschnitts `POST /world-profiles/generate/{section}` |
| Regeln und Spielleitung | `GET/PUT …/rules`, `POST …/admin/commands`, `GET …/admin/npcs`, Orte, Regionen und NPCs bearbeiten (nur im Spielleitermodus) |
| Bilder | `GET /images/status`, `GET /images/{id}`, `POST …/images/requests` (202), `…/images/jobs`, `POST …/images/upload` |

### 9.3 SSE (Zug)

`GET /api/v1/campaigns/{id}/turns/{tid}/events`:

| Ereignis | Inhalt |
|---|---|
| `status` | `{phase}`: `interpreting`, `rolling`, `narrating`, `applying`, `npc_turns`, `events`, `background` |
| `roll` | `{check, label, die, skill, attribute_bonus, circumstance, total, dc, opponent_total, grades, outcome}`: `label` ist der Anzeigename (Fertigkeit der Welt, sonst Attribut), `grades` die kleinste Summe je Erfolgsgrad (`[{degree, total, die_at_least}]`, aus `success_steps`, gleiche Regeln wie `classify`); bei einer Suche nach Versteckten bleiben `opponent_total` und `grades` leer, damit nichts verraten wird, bei `trivial` ist `grades` leer |
| `initiative` | `{order, ambush}`: der Kampf beginnt, jeder Wurf der Reihenfolge, bei einem Hinterhalt Heimlichkeit gegen passive Wahrnehmung |
| `attack` | `{attacker_id, target_id, die, dice, edge, total, dc, hit, damage, defeated}` (`dice`: beide W20 bei Vorteil/Nachteil) |
| `narration_delta` | `{text}` |
| `awaiting_input` | `{kind: "roll" \| "question", prompt, subject}`; Antwort per `POST …/turns/{tid}/input` |
| `turn_completed` | `{turn}` wie `GET …/turns/{tid}` |
| `turn_failed` | `{code, title}` |

Heartbeat alle 15 s. Der Stream ist nicht die Wahrheit: Nach einem Reconnect liefert `GET …/turns/{tid}` den Endstand. Langlaufende Generierung (neues Spiel, unerkundete Orte) meldet Fortschritt über `GET /progress/{pid}/events`; schließt der Client die Anfrage, bricht das Backend ab und speichert nichts.

## 10. Datenflüsse

- **Neues Spiel** (`POST /campaigns`): Generierung in kleinen, einzeln geprüften Antworten (neue Fraktionen bei Bedarf, Startregion, Startausstattung, Start-Ort) → `state.json` → Intro. Gespeichert wird erst nach Erfolg.
- **Bewegung** (`POST …/move`): Ausgang prüfen → unerkundeten Ort bei Bedarf generieren → Zeit, Begleiter, fällige Ereignisse, Ortsgefahr → Commit.
- **Lebendige Welt:** Bei jedem Zeitfortschritt rechnet die Domäne deterministisch weiter (Tagesabläufe, NPC-Bewegung, Ereignisse, Bedürfnisse). Wichtige NPCs handeln zusätzlich über die Hintergrund-Lane, mit Budget und derselben Validierung wie der Spieler. Ohne KI bleibt die Welt lebendig, nur weniger erzählerisch.
- **Hintergrundjobs** nach dem Commit eines Zuges als `asyncio`-Task: Laden unter dem Lock, KI ohne Lock, Commit unter dem Lock nur bei unveränderter Kampagnenversion. Ein neuer Zug bricht den Job ab; veraltete Ergebnisse werden verworfen. Jobs: Offscreen-Aktionen wichtiger NPCs, Details skizzierter NPCs, Szenenzusammenfassungen, Plotnotizen, Aufräumen der Mysterien.

## 11. Fehlerbehandlung und Beobachtbarkeit

- Domänenfehler sind Exceptions mit `code`; ein zentraler Handler bildet sie auf Problem Details ab. Unerwartete Fehler werden mit Stacktrace geloggt, nach außen geht `internal_error` mit `request_id`.
- **Logging:** JSON auf stdout mit `request_id`, `campaign_id`, `turn_id`, `event`, `duration_ms`. KI-Aufrufe loggen `purpose`, `provider`, `model`, Tokens, Kosten, Latenz, Versuche und Ergebnis.
- **Kein Prompt-Volltext**, außer mit `AI_DEBUG_LOG_PROMPTS=true` (Datei unter `DATA_DIR/debug/`, nie stdout).
- **Redaktion:** Keys aus `AI_PROVIDERS` und Werte von Variablen auf `_KEY`, `_TOKEN`, `_SECRET` sowie `Authorization`-Header werden maskiert; Test mit Kanarienwert.
- **Zugprotokoll** (`turns/<id>.json`): Würfe, DCs, Vorschläge und Ablehnungsgründe zum Nachvollziehen.

## 12. Sicherheit

| Maßnahme | Umsetzung |
|---|---|
| Keine Prozessausführung, kein Code-Laden | Kein `subprocess`, `os.system`, `eval`, `exec`, `pickle`, unsicheres `yaml.load` in `app/`. |
| Provider nur aus der Umgebung | Keine Route liest oder schreibt Provider-Konfiguration; `CampaignRules` haben keine URL- oder Key-Felder (`extra=forbid`). |
| Secrets nie in Antworten | Suiteweiter ASGI-Wächter: jede Test-App trägt einen Kanarien-Key, jede Antwort wird durchsucht. |
| Netzwerk | uvicorn bindet standardmäßig `127.0.0.1`; im Container veröffentlicht Compose nur `127.0.0.1:8080` (nginx), das Backend hat keinen Port. Origin-Prüfung gegen `ALLOWED_ORIGINS` für Mutationen und SSE. |
| Pfade | nur validierte IDs unter `DATA_DIR`; Pfad-Fuzzing über jede Route. |
| Größen | 413 ab 16 MiB angegebener Länge (Backend und nginx), Uploads 10 MiB. |
| Uploads | PNG/JPEG/WebP/GIF, Struktur bis zum Endmarker, Polyglots und abweichender `Content-Type` abgewiesen; Auslieferung mit `nosniff` und `default-src 'none'`. |
| Container | Nicht-root, Dateisystem schreibgeschützt bis auf `/data` und `/tmp`, `cap_drop: ALL`, `no-new-privileges`. |
| Bundle | `check-dist.mjs` bricht den Build bei Secret-Mustern oder MSW ab. |
| Abhängigkeiten | gepinnt (`uv.lock`, `package-lock.json`). |

Es gibt keine Authentifizierung: Die Anwendung ist für eine Person auf dem eigenen Rechner gedacht und darf nicht ins Netz gestellt werden.

## 13. Docker

```mermaid
flowchart LR
  user((Browser)) -- 127.0.0.1:8080 --> fe[frontend<br/>nginx · / → dist · /api → backend:8000]
  fe --> be[backend<br/>python:3.12-slim · uvicorn · non-root]
  be --- vol[(volume ai_rpg_data → /data)]
  be -. HTTPS .-> ai[(KI-Provider)]
```

- **`compose.yaml`** (Betrieb): `backend` mit Image-Ziel `runtime` (nur `.venv` und `app/`), `env_file: .env` optional und nur hier, `DATA_DIR=/data` fest, Volume `ai_rpg_data` (fester Name), Healthcheck, `extra_hosts: host.docker.internal:host-gateway`, kein Port. `frontend` mit nginx auf 8080 (Nicht-root), `127.0.0.1:8080:8080`. nginx: `/api/` ohne Pufferung (SSE), `proxy_read_timeout 1h`, `client_max_body_size 16m`, SPA-Fallback, `/assets/` cachebar.
- **`compose.dev.yaml`** (Überlagerung für Entwicklung): Backend-Ziel `dev` (Dev-Abhängigkeiten) mit `uvicorn --reload` unter **debugpy** auf `127.0.0.1:5678`, `backend/app` nur lesend eingebunden; Frontend als Vite-Dev-Server auf 8080 mit Proxy auf das Backend.
- **`compose.e2e.yaml`** (Überlagerung für Playwright): Backend-Ziel `e2e` mit Fake-KI, ohne `.env`, eigenes Projekt `ai_rpg_e2e` und Volume `ai_rpg_e2e_data`.
- Ohne `.env` startet alles; die UI zeigt „KI nicht konfiguriert“.
- Secrets nur zur Laufzeit aus `.env`, nie im Image oder als Build-Argument (`.dockerignore`).

## 14. Tests

| Ebene | Werkzeug | Offline | Inhalt |
|---|---|---|---|
| Domäne | pytest | ja | Regeln, Formeln, Commands, Invarianten, Property-Tests mit Seed-RNG |
| KI-Format | pytest + FakeGateway | ja | Parser, Schemafehler, Reparatur, alle `AIError`-Pfade |
| Vorschläge | pytest | ja | jede Grenze aus §7.4 und jede Ablehnung |
| Persistenz | pytest + `tmp_path` | ja | Atomarität, Roundtrip, Migrationen, Pfade, Korpus großer Spielstände |
| API | pytest + httpx | ja | Verträge, Statuscodes, Fehlerformat, SSE, Kanarien-Wächter, Pfad-Fuzzing, Performance (Zug < 200 ms ohne KI, 4-MB-Spielstand < 100 ms) |
| Frontend | Vitest + Testing Library + MSW | ja | Komponenten, Zustände, Formulare, i18n ohne fehlende Schlüssel |
| E2E | Playwright gegen Vite + `tests/e2e_server.py` oder gegen Docker (`compose.e2e.yaml`) | ja | Spielflüsse, axe, 375/768/1280 px in jedem Theme, Tastatur |
| Smoke | pytest `-m external_ai` | **nein** | echter Provider, nur mit `RUN_EXTERNAL_AI_TESTS=1` |

Wächter in `backend/tests/conftest.py`: Netzwerk gesperrt (jeder Verbindungsversuch lässt den Test scheitern), keine Schreibzugriffe im Repository während des Laufs, Kanarien-Key in jeder Antwort geprüft. Die Fake-KI ist nur mit `APP_ENV=test` **und** `AI_FAKE_SCRIPT` aktiv und liegt nur in `tests/`; das Betriebs-Image enthält sie nicht.

## 15. Erweiterbarkeit

| Erweiterung | Heute | Später |
|---|---|---|
| Benutzer und Login | `owner_id="local"` an jeder Kampagne; `current_user()` liefert einen festen Nutzer. | `current_user()` liest Session oder Token; Router bleiben gleich. |
| SQL | Protokoll `CampaignRepository` mit `expected_version`. | `SqlCampaignRepository`, Export/Import JSON → SQL. |
| Mehrere Kampagnen | vorhanden | – |
| Weitere KI-Provider | ein Eintrag in `AI_PROVIDERS` | – |
| Weitere Themes | ein Ordner unter `src/themes/` plus eine Registry-Zeile | – |

Annahmen: eine Person, lokal, ein Backend-Prozess pro Datenverzeichnis; Spielstände bis etwa 10 MB.
