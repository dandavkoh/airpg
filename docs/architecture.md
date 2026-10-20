# Architektur

> Status: **Planung (Phase 1), Stand 2026-10-11, aktualisiert mit den Entscheidungen E-02, E-04, F-01 bis F-04.** Nichts in diesem Dokument ist implementiert. Aussagen über das Altprojekt sind belegt und mit Quelle versehen. Aussagen über die Zielarchitektur sind Planung.
> Funktionsumfang, IDs und Status: [feature-parity.md](feature-parity.md). Reihenfolge: [roadmap/backend.md](roadmap/backend.md), [roadmap/frontend.md](roadmap/frontend.md).

---

## 1. Ist-Architektur (Altprojekt `legacy/`)

### 1.1 Überblick

Das Altprojekt ist ein Node.js-Monolith auf Basis von Express 4, Nunjucks, `ws` und Cytoscape. Es gibt keinen Build-Schritt außer SCSS.

| Bereich | Umfang |
|---|---|
| Backend-JS im Root | ~182k LOC |
| Davon die drei größten Dateien | `api.js` 56k, `server.js` 36k, `Events.js` 19k |
| UI | `views/index.njk` 43,8k Zeilen mit Inline-JS, `public/js/chat.js` 11,6k |
| HTTP-Routen | ~214, ohne Authentifizierung |
| Prompt-Templates | 155 Nunjucks-Templates mit XML-Ausgabeformat |
| Slash-Befehle | 56 |
| Tests | 438 Dateien `node:test` mit 2290 Tests, dazu 20 Playwright-Specs |

```mermaid
flowchart LR
  B[Browser<br/>index.njk + chat.js] -- fetch /api/* --> S
  B <-- WebSocket /ws --> RH[RealtimeHub]
  subgraph S[server.js + api.js  ·  ein Prozess, globaler In-Memory-Zustand]
    G[Globals<br/>currentPlayer, Config, Zeit]
    P[Player / Location / Region / Thing / Quest …<br/>statische Registries]
    E[Events.js<br/>XML-Event-Checks → Mutationen]
    T[chat_tool_calls.js<br/>47 Tools, mutieren direkt]
    L[LLMClient.js<br/>OpenAI-kompatibel, CLI-Bridges, llama.cpp]
    M[ModLoader / ModExtensionRegistry]
  end
  L --> AI[(LLM-Provider)]
  S --> FS[(saves/ autosaves/<br/>21 JSON-Dateien je Spielstand)]
  S --> IMG[(ComfyUI / NanoGPT / OpenAI Images)]
```

### 1.2 Kernbefunde (BELEGT)

1. **Implizite Kopplung.**
   - `api.js` läuft in `with (scope)` über ein Scope-Objekt mit rund 140 Einträgen aus `server.js` (Sloppy Mode).
   - Fachlogik, HTTP, Prompt-Orchestrierung und Persistenz stehen in denselben Handlern, zum Beispiel `/api/craft` mit rund 1490 Zeilen.
2. **Globaler Zustand.**
   - Es gibt genau eine aktive Welt pro Prozess.
   - Entitäten liegen in statischen Registries der Klassen.
3. **Die KI mutiert direkt.**
   - Tool-Calls im Fließtext-Prompt (`deleteThing`, `updateCharacterFields` usw.) ändern den Zustand sofort.
   - Event-Handler werden sequenziell angewendet, ein Teilfehler hinterlässt einen teilweise mutierten Zustand.
   - Fachliche Grenzen fehlen teilweise (siehe BUG-03, BUG-05, BUG-06).
4. **Deterministischer Kern vorhanden.**
   - Proben, Kampf, Zeit, Wetter, Bedürfnisse, Reisezeiten und Belohnungen sind Code.
   - Die KI wählt Skill, Schwierigkeit und Modifikatoren, rechnet aber nicht.
   - **Dieses Muster wird übernommen und gehärtet.**
5. **Persistenz.**
   - Ein Verzeichnis pro Spielstand mit 21 Dateien, geschrieben mit `Promise.all(writeFile)`. Das ist nicht atomar.
   - Die Versionierung beruht auf Ad-hoc-Migrationen (Version 1.2).
6. **Sicherheit.**
   - Keine Authentifizierung, Standard-Bind auf `0.0.0.0`.
   - `POST /api/test-config` startet beliebige Executables, weil der Bridge-Command aus dem Request-Body kommt (`api.js:55225` → `spawn` in `CodexBridgeClient.js:716`).
   - `GET /config` rendert den API-Key (`views/config.njk:213`).
   - `/config`, `/api/game-config-override` und `/set` können Endpoint und Key umbiegen.
   - Details in §12.
7. **Kosten.**
   - Ein normaler Zug braucht 4–7 LLM-Aufrufe, dazu Hintergrundprompts.
   - Mit TinyBrain sind es 25–50 Aufrufe. Diese Zahl ist VERMUTET und aus Template-Tags hochgerechnet.

---

## 2. Zielarchitektur – Überblick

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
    AIG[AI-Gateway<br/>LiteLLM Router · Prompts · Schemas]
    REP[Repository<br/>JSON-Dateien, atomar]
  end
  UI -- HTTPS/HTTP JSON + SSE --> NG --> API
  API --> APP --> DOM
  APP --> AIG --> EXT[(Externe KI-APIs<br/>OpenRouter u. a.)]
  APP --> REP --> VOL[(Docker-Volume /data)]
```

Leitregeln:

- **Backend ist autoritativ.** Das Frontend zeigt an und erfasst Eingaben. Es berechnet keine Würfe, Werte oder Zustandsübergänge.
- **Die KI schlägt vor, die Domäne entscheidet.** Siehe §7.4.
- **Ein Zug wirkt atomar.** Entweder werden alle validierten Änderungen eines Zuges committet und persistiert oder keine.
- **Abhängigkeiten zeigen nach innen:** `api → application → domain`. `domain` importiert weder FastAPI noch LiteLLM noch das Dateisystem.

---

## 3. Architekturentscheidungen (ADR-Kurzform)

| # | Entscheidung | Begründung | Alternativen |
|---|---|---|---|
| ADR-01 | **Neubau nach Verhalten statt 1:1-Portierung.** Legacy-Code ist Spezifikation, nicht Vorlage. | 180k LOC Gott-Dateien; Tests prüfen Quelltext-Slices; Portierung würde die Kopplung konservieren. | Zeilenweise Übersetzung: abgelehnt. |
| ADR-02 | **FastAPI + Pydantic v2.** | Vorgabe; OpenAPI-Vertrag; Pydantic validiert sowohl API-Eingaben als auch KI-Ausgaben mit demselben Werkzeug. | Kein Grund für eine Abweichung gefunden. |
| ADR-03 | **LiteLLM als einzige Provider-Schicht** (Python-SDK, `litellm.Router`), kein separater Proxy-Container. | Vorgabe; Router bringt Retries, Fallbacks, Timeouts und Cooldown mit; kein zusätzlicher Dienst nötig. | LiteLLM-Proxy: zusätzlicher Container ohne Mehrwert für eine Einzelinstanz. |
| ADR-04 | **JSON statt XML als KI-Ausgabeformat** für strukturierte Teile; Prosa bleibt Freitext. | Pydantic-Validierung, `response_format`/JSON-Schema, wo der Provider es kann; einheitliche Reparatur-Retries. | XML wie im Legacy-Code: eigener Parser nötig, Schema doppelt gepflegt. |
| ADR-05 | **Prompt-Templates mit Jinja2.** Die Nunjucks-Templates werden inhaltlich übernommen und syntaktisch angepasst. | Nunjucks ist Jinja2-nah; das bewahrt die Prompt-Qualität des Altprojekts. | Prompts neu schreiben: Qualitätsverlust. |
| ADR-06 | **Dateibasierte Persistenz:** eine atomar geschriebene `state.json` pro Kampagne plus rotierende Snapshots. | Atomarität ohne Mehrdatei-Koordination; Spielstände bis ca. 4 MB (größte Legacy-Fixture: 4,3 MB) sind in Millisekunden geschrieben; Undo (NF-02) wird trivial. | 21 Dateien wie Legacy: nicht atomar. SQLite: vom Auftrag zurückgestellt. |
| ADR-07 | **Repository-Protokoll** (`CampaignRepository`) mit genau einer Implementierung (JSON). | Vorgabe zur SQL-Austauschbarkeit; das Protokoll ist die einzige Abstraktion dafür. | ORM jetzt: verfrüht. |
| ADR-08 | **SSE statt WebSocket** für Zugfortschritt und Erzähl-Streaming. | Datenfluss ist einseitig; Rückfragen (`awaiting_roll` / `awaiting_input`) werden als Zugzustand plus REST modelliert. SSE läuft durch nginx und braucht keine eigene Session-Logik. | WebSocket wie Legacy: bidirektional nicht nötig, Origin- und Auth-Fragen aufwendiger. |
| ADR-09 | **TanStack Query** für Serverzustand; React-State für UI-Zustand; kein globaler Store. | Verhindert eine zweite Kopie des autoritativen Zustands; Invalidierung nach Mutationen. | Redux/Zustand: würde Serverzustand duplizieren. |
| ADR-10 | **TS-Typen aus OpenAPI generieren** (`openapi-typescript`). | Ein Vertrag, keine divergierenden Modelle (Auftrag §5.3). | Handgeschriebene Typen: Drift. |
| ADR-11 | **Zwei Container:** `backend` (uvicorn) und `frontend` (nginx mit statischem Build und Proxy). | Klare Trennung; Secrets nur im Backend-Container; ein Port nach außen. | Ein Container: einfacher, aber mischt Laufzeiten. |
| ADR-12 | **Keine Plugin-API.** | Auftrag: Plugins und Mods ausgeschlossen (EX-01). | – |
| ADR-13 | **Seed-RNG pro Kampagne.** Jeder Wurf wird im Zugprotokoll gespeichert. | Reproduzierbare Tests und nachvollziehbare Ergebnisse (TI-04). | `random` ohne Seed: nicht testbar. |
| ADR-14 | **Sprachneutraler Kern, mehrsprachige Oberfläche.** Code und strukturierte Daten nutzen kanonische Formate (§7.6). Die UI ist über i18n übersetzt (en, de). Die Erzählung folgt der Kampagnensprache. | Entscheidung F-04; Legacy-Parser für englische Freitext-Formate brechen in anderen Sprachen. | Freitext parsen: sprachabhängig und fehleranfällig. |
| ADR-15 | **Module, Implantate und Zauber sind Domänenmodule**, keine Erweiterungspunkte. | Entscheidung F-02; Plugins bleiben ausgeschlossen (ADR-12). | Generische Hook-Registry wie im Legacy-Code: wäre eine Plugin-API durch die Hintertür. |

---

## 4. Begründung der Technologieauswahl

### Backend

- **Python 3.12** und **FastAPI**.
- **Pydantic v2** und **pydantic-settings** für die Konfiguration aus der Umgebung.
- **LiteLLM** als Provider-Schicht (exakt gepinnt `==1.105.0`, seit B3; Versionssprünge nur mit erneutem Lauf der Gateway-Tests).
- **Jinja2** für Prompts (exakt gepinnt `==3.1.6`, seit B3).
- **PyYAML** für die Übernahme von `defs/*.yaml`.
- stdlib `logging` mit eigenem JSON-Formatter (entschieden in B0; structlog nicht nötig).
- **uvicorn** als ASGI-Server (Laufzeitabhängigkeit seit B0).
- **pytest** und `httpx` (`ASGITransport`) für API-Tests. Async-Tests laufen über das pytest-Plugin von `anyio` (kommt mit Starlette), `pytest-asyncio` entfällt (B0). Starlettes `TestClient` ist mit `httpx` als veraltet markiert und wird nicht genutzt.
- **ruff** und **mypy** (strict für das ganze Paket `app`, seit B0). `types-pyyaml` liefert die Typen für PyYAML (B1).
- **pytest-cov** für die Abdeckungsprüfung von `domain/rules` und `domain/characters` (≥ 90 %, B1).
- Property-Tests laufen mit dem eigenen Seed-RNG (`app/domain/rules/dice.py`); `hypothesis` wird nicht benötigt (B1).
- Paketverwaltung mit **uv**. Ein Lockfile ist Pflicht.

### Frontend

- **React 18**, **TypeScript** (strict), **Vite** und **Tailwind CSS**.
- **TanStack Query** und **React Router**.
- **Radix UI Primitives** für Dialog, Tabs, Popover, Tooltip und DropdownMenu. Begründung: 43 Legacy-Modals und die Barrierefreiheitspflicht. Fokusfallen und Tastaturbedienung nicht selbst bauen.
- **Cytoscape** für Karten und Graphen. Das ist bereits Legacy-Abhängigkeit, ihr Verhalten ist bekannt. Eingebaut in S39 als `cytoscape@3.34.3` (exakt gepinnt, bringt eigene Typen mit), nur per dynamischem Import in `features/map/MapGraph.tsx` geladen; die Karte ist für Hilfstechnik verborgen, die Liste daneben ist gleichwertig.
- **Vitest**, **Testing Library**, **MSW** und **Playwright**.
- **Lighthouse** als Dev-Abhängigkeit für die Performance-Messung in F8 (LCP der Abenteuer-Ansicht), freigegeben vom Nutzer am 2026-10-19; nur lokal, nicht im Bundle.
- Schriften selbst gehostet über `@fontsource`. Keine CDN-Abhängigkeit.
- **i18next** mit **react-i18next** für UI-Texte: Interpolation, Plural, Namespaces, Lazy-Loading pro Sprache. Datum, Zahl und relative Zeit formatiert der Browser mit `Intl`, keine Zusatzbibliothek.
- Festgelegt in F0 (S15): Node 24 (`.nvmrc`), Lockfile `package-lock.json`. **TypeScript 5.9**, nicht 6/7: `openapi-typescript` 7 verlangt `typescript@^5`, `typescript-eslint` 8 höchstens 6.0. **Tailwind CSS 4** über `@tailwindcss/vite`; das „Preset“ aus `src/design/` wird in F1 als CSS-Datei mit `@theme` umgesetzt (Tailwind 4 ist CSS-first). **React Router 7** (Paket `react-router`). **ESLint 10** mit `typescript-eslint` (strict) und `eslint-plugin-react-hooks`. **Vitest 5** mit jsdom, **MSW 3** (nur Tests), **Playwright** (Chromium). Sprachkataloge sind klein und werden gebündelt; Lazy-Loading pro Sprache erst, wenn die Kataloge groß werden.
- Festgelegt in F1 (S16): `@radix-ui/react-dialog`, `-tabs`, `-tooltip`, `-popover` (DropdownMenu erst bei Bedarf); `@fontsource/*` je Theme (Literata, Cinzel, Source Sans 3, IBM Plex Sans, Orbitron, JetBrains Mono, Lora, Caveat, Inter; Begründung in `frontend/AGENTS.md` §4); `@axe-core/playwright` (Dev) für die axe-Prüfung. Toast ist eigener Code (Live-Region plus Timer) statt Radix Toast.

### Bewusst nicht eingeplant (YAGNI)

- ORM, Message-Broker, Celery oder Redis. Hintergrundjobs laufen als `asyncio`-Tasks im Prozess, siehe §9.3.
- Formular-Bibliothek. Wird erst eingeführt, wenn ein Formular sie nachweislich braucht; Kandidat ist der Weltprofil-Editor.
- State-Manager.
- Markdown-Renderer. Wird erst eingeführt, wenn KI-Prosa nachweislich Markdown enthält.

---

## 5. Backend-Modulstruktur

Die Module sind aus den fachlichen Grenzen des Inventars abgeleitet (TURN, CHR, WLD, ITM, STY, PER, AI). Das Verzeichnis existiert noch nicht.

```
backend/
  pyproject.toml, uv.lock
  app/
    main.py                 # App-Factory, Router-Registrierung, Lifespan
    core/                   # settings.py (pydantic-settings), errors.py, logging.py, ids.py, rng.py, clock.py
    api/v1/                 # Router je Bereich; nur HTTP <-> Anwendungsdienst, keine Regeln
      campaigns.py turns.py characters.py world.py items.py quests.py factions.py
      story.py settings_profiles.py images.py admin.py health.py
    application/            # Use-Cases, Transaktionsgrenze (Lock → load → domain → AI → validate → apply → save)
      turn_service.py campaign_service.py generation_service.py crafting_service.py barter_service.py
      background_jobs.py      # Hintergrundprompts mit Budget
    domain/                 # REINE Fachlogik, keine I/O
      state.py              # GameState-Aggregat (Pydantic), Invarianten
      commands.py           # Command-Union (alle erlaubten Zustandsänderungen) + apply()
      rules/                # dice.py checks.py formulas.py combat.py progression.py
      characters/           # actor.py attributes.py skills.py needs.py status_effects.py dispositions.py party.py inventory.py gear.py implants.py spells.py
      world/                # location.py region.py exits.py travel.py time.py calendar.py weather.py danger.py vehicles.py scheduled_events.py random_events.py
      items/                # thing.py containers.py crafting.py barter.py rarity.py modules.py
      story/                # quests.py factions.py trackers.py mysteries.py relationships.py memories.py summaries.py
      defs/                 # Loader für YAML-Definitionen (übernommen aus legacy/defs) + optional/ + lang/<bcp47>/ (Slopwords, Namenssperrlisten)
      content/              # mitgelieferte Startprofile und Demo-Kampagne (NF-13)
    ai/
      gateway.py            # AIGateway: complete_text / complete_structured / stream_text (LiteLLM Router)
      providers.py          # Parsing AI_PROVIDERS / AI_ROUTES → Router-Konfiguration
      fake.py               # FakeGateway für Tests (skriptbare Antworten)
      prompts/              # Jinja2-Templates (aus legacy/prompts portiert)
      schemas/              # Pydantic-Schemas für KI-Ausgaben (Intent, ProposedChange, Generatoren)
      proposals.py          # ProposedChange → Validierung → Command(s)
      budget.py             # Aufrufbudget pro Zug/Kampagne, Rate-Limit-Schutz
    persistence/
      repository.py         # Protocol CampaignRepository, SettingsRepository
      json_store.py         # atomare Dateioperationen, Pfadvalidierung
      migrations.py         # schema_version-Kette
      # Legacy-Loader (TI-12) liegt seit B2 unter tests/legacy_fixtures/, nicht im Paket
  tests/
    unit/ integration/ api/ legacy_fixtures/ smoke/   # smoke = echte KI, nur explizit aktiviert
```

**Abweichungen seit B5:**
- `domain/commands.py` enthält 28 Commands mit `apply`; KI-Vorschläge kennen 22 `ProposedChange`-Typen plus `time_passed` aus der Deutung.
- `domain/rules/campaign.py` (`CampaignRules`), `domain/new_game.py`, `domain/naming.py` (FP-089), `domain/items/rarity.py`, `domain/characters/spec.py`, `domain/content/` (Startprofile), `domain/modifiers.py` (Modifikatoren aus Ausrüstung, Modulen, Implantaten, Ort), `domain/world/clock.py` (Tagesabschnitt, Datum, Licht; FP-069).
- `ai/context.py`, `ai/schemas/{changes,generation}.py`.
- `application/{campaign_service,generation_service,turn_service,world_profiles}.py`, `api/v1/{campaigns,turns,world_profiles,deps}.py`.
- Weltprofile speichert `SettingsRepository` in `persistence/repository.py`.
- Szene, Orte, Regionen, Quests und Verlauf liegen in `api/v1/campaigns.py`. Eigene Router `world.py`, `characters.py` und `quests.py` gibt es erst, wenn dort mehr als Lesezugriffe nötig sind.

**Abweichungen seit B2:** `domain/state.py`, `domain/fields.py` (gemeinsame Feldtypen mit Längengrenzen), `domain/world/{time,calendar,location,region,exits,profile,scheduled_events}.py`, `domain/items/thing.py`, `domain/story/{quests,factions,trackers,mysteries,history}.py`, `domain/characters/spells.py`. `domain/commands.py` folgt in B5 mit den ersten Commands. Der Legacy-Loader liegt unter `tests/legacy_fixtures/` (nur Tests). Datenmodell: [data-model.md](data-model.md).

**Abweichungen seit B1:** Seed-RNG (`domain/rules/dice.py`) und ID-Typ (`domain/ids.py`) liegen in der Domäne statt in `core/`, damit `domain` von keiner anderen Schicht abhängt. `domain/defs/` liest die mitgelieferten YAML-Dateien über `importlib.resources`; das ist statischer Programminhalt, kein Kampagnen-I/O.

### Verantwortlichkeiten und Grenzen

| Schicht | Darf | Darf nicht |
|---|---|---|
| `api` | Validiert das Request-Schema, ruft genau einen Anwendungsdienst auf, mappt Fehler auf HTTP. | Regeln ausführen, Dateien lesen, KI aufrufen. |
| `application` | Orchestriert die Abläufe, hält die Transaktionsgrenze und den Lock, ruft KI und Repository auf. | Regeln duplizieren. |
| `domain` | Berechnet und validiert, wendet Commands auf `GameState` an. | I/O jeder Art, Zufall ohne übergebenen RNG, Uhrzeit ohne übergebene Clock. |
| `ai` | Rendert Prompts, ruft Modelle auf, parst und validiert das **Format**. | Den Zustand ändern. Fachliche Validierung liegt in `ai/proposals.py` mit Domänenregeln. |
| `persistence` | Liest und schreibt atomar, migriert, importiert. | Fachentscheidungen treffen. |

---

## 6. Frontend-Modulstruktur

```
frontend/
  src/
    app/          # Router, Providers (QueryClient), AppShell, ErrorBoundary
    api/          # client.ts (fetch-Wrapper, Fehlerformat), schema.d.ts (generiert), sse.ts, queries/<bereich>.ts
    design/       # semantische Token-Namen, tailwind preset, primitives/ (Button, Panel, Dialog, Tabs, Tooltip, Meter, Badge, Toast, EmptyState, ErrorState, Skeleton), effects/ (Effekt-Varianten der Themes)
    themes/       # ein Ordner pro Theme (fantasy/, cyberpunk/, journal/) + index.ts (Registry), siehe §6.1
    features/
      campaigns/  new-game/  adventure/  character/  party/  quests/  factions/
      map/  story-tools/  world-profiles/  settings/  diagnostics/
    lib/          # reine Helfer (Formatierung, Zeitlabels)
  e2e/            # Playwright gegen echten Backend-Container mit Fake-KI
```

Zustandsarten:

| Art | Werkzeug | Beispiel |
|---|---|---|
| Serverzustand (autoritativ) | TanStack Query; Invalidierung nach Zug und Mutation | Charakter, Ort, Quests |
| Laufender Zug | SSE-Stream; endet mit `turn_completed` und löst die Invalidierung aus | Erzählung als Teiltext, Fortschritt |
| UI-Zustand | `useState`/`useReducer` lokal | offener Dialog, aktiver Tab |
| Formulare | kontrollierte Komponenten; Fehler kommen aus dem Backend-Fehlerformat | Neues Spiel |
| Präferenzen | `localStorage` | Schriftgröße, reduzierte Bewegung, UI-Sprache, App-Standard-Theme, Theme-Überschreibung pro Kampagne |

### 6.1 Themes (Entscheidung F-05 des Nutzers, 2026-10-18)

Das Aussehen passt zum Setting: ein Fantasy-Abenteuer wirkt wie Tinte auf Pergament mit magischen Hervorhebungen, ein Cyberpunk-Abenteuer wie ein Terminal mit digitalen Würfeln. Umgesetzt wird das zentral, nach demselben Muster wie Dark/Light-Mode:

- **Umschalten:** Das Attribut `data-theme="<id>"` am `<html>`-Element wählt das Theme. Mehr passiert beim Wechsel nicht; kein Neuladen, kein Theme-Code in Features.
- **Semantische Tokens:** Komponenten verwenden **nur** Rollen-Tokens, nie Farb- oder Theme-Namen: Flächen (`--surface-base`, `--surface-raised`, `--surface-reading`), Text (`--text-primary`, `--text-muted`, `--text-on-reading`), Akzente (`--accent-action`, `--accent-highlight`, `--accent-ai`), Semantik (Erfolg, Gefahr, Warnung, Info), Ergebnisgrade, Schriftrollen (`--font-narrative`, `--font-display`, `--font-ui`), Radien, Schatten, Hintergrund-Textur, Bewegungsdauern. Die verbindliche Liste der Pflicht-Tokens legt F1 in `src/design/` fest; Tailwind-Klassen zeigen auf diese Variablen.
- **Ein Theme = ein Ordner** `src/themes/<id>/`: `tokens.css` (alle Pflicht-Tokens unter `[data-theme="<id>"]`), eigene Schriften (`@fontsource`, nur für dieses Theme geladen) und Hintergrund-Texturen, `theme.ts` mit dem Manifest (`id`, i18n-Schlüssel des Namens, gewählte Effekt-Varianten).
- **Effekte:** Animationen mit Bedeutung sind als kleine, feste Menge von Varianten im Designsystem gebaut (`src/design/effects/`); ein Theme **wählt** Varianten und bringt keinen eigenen Komponenten-Code mit. Vorgesehen: Erscheinen des Erzähltexts (`ink`: Tinte zieht ins Papier; `typewriter`: Terminal-Ausgabe mit Cursor; `message`: Nachrichten bzw. Tagebucheintrag), Würfelergebnis (`dice-ink`, `dice-digital`, `dice-phone`), Hervorhebung (`glow-arcane`, `glow-neon`, `marker`). Alle Varianten respektieren `prefers-reduced-motion` (dann nur Opazität), verdecken nie Information und blockieren nie Eingaben. Neue Varianten entstehen, wenn ein Theme sie braucht.
- **Registry:** `src/themes/index.ts` listet die Themes. Hinzufügen heißt Ordner anlegen und eine Zeile eintragen, Entfernen heißt beides löschen. Ein generischer Test prüft **jedes** registrierte Theme: alle Pflicht-Tokens definiert, Kontrast aller Text-Token-Paare ≥ 4,5:1, axe auf `/_design` ohne `serious`/`critical`. Ein neues Theme ist damit automatisch abgesichert. Einen Theme-Editor für Spieler gibt es nicht; Themes baut die Entwicklung.
- **Erste Themes** (Details und Schriftwahl begründet F1):
  - `fantasy`: Nacht- und Tintenflächen, Pergament für Lesebereiche, Glut und Gold für Aktionen, Arkan-Violett für KI-Status; Erzählung erscheint wie Tinte, magische Hervorhebung.
  - `cyberpunk`: dunkle Bildschirmflächen, Neon-Akzente, Monospace- bzw. Terminalschrift für UI, Scanlines nur als Hintergrund-Textur; Erzählung als Terminal-Ausgabe, digitale Würfel.
  - `journal` („Tagebuch“, Gegenwart): Notizbuch- bzw. Smartphone-Anmutung, Handschrift höchstens für Überschriften, Erzählung als Tagebucheintrag oder Nachrichtenverlauf.
- **Welches Theme gilt:** Das Weltprofil trägt den Darstellungsschlüssel `ui_theme` (Theme-ID, sprachneutral; additives, **optionales** Feld `WorldProfile.ui_theme`, seit S18; der geplante Name `theme` war schon vergeben: `WorldProfile.theme` ist seit S12 das erzählerische Thema der Welt, Freitext für die Prompts, und bleibt das). Eigene Weltprofile brauchen kein Theme: Ohne Angabe gilt das App-Standard-Theme. Die mitgelieferten Startprofile setzen ihn (`frontier-fantasy` → `fantasy`, `salvage-station` → `cyberpunk`). In einer Kampagne gilt das Theme ihres Weltprofils; der Spieler kann es pro Kampagne in den Einstellungen überschreiben (Präferenz, nicht spielrelevant). Außerhalb einer Kampagne (Kampagnenliste, Einstellungen) gilt das App-Standard-Theme (Standard `fantasy`); das Formular „Neues Spiel“ zeigt das Theme des gewählten Weltprofils als Vorschau. Eine unbekannte oder entfernte Theme-ID fällt ohne Fehler auf das App-Standard-Theme zurück. Das Backend kennt keine Theme-Liste und prüft nur das ID-Format.
- **Umsetzung (S16):** Die Pflicht-Tokens und die Kontrast-Paare stehen in `src/design/tokens.ts`; das Tailwind-„Preset“ ist `src/design/theme.css` (`@theme inline reference`: Klassen zeigen auf die Tokens, ohne eigene Variablen, die Standardpalette ist entfernt). Die Registry `src/themes/index.ts` besteht aus einer Re-Export-Zeile pro Theme (`export { default as <id> } from './<id>/theme'`); `src/design/theme/registry.ts` liest sie und registriert die Theme-Namen aus dem Manifest (`names` je UI-Sprache) als i18n-Schlüssel `themes:<id>`. So liegt auch der Name im Theme-Ordner, und Anlegen/Entfernen berührt keine Sprachkataloge (Abweichung von „i18n-Schlüssel des Namens“ im Manifest: Der Schlüssel entsteht aus dem Manifest). Das App-Standard-Theme steht in `src/themes/default.ts`. `tokens.css` wird mit dem Manifest geladen (klein, auf `[data-theme]` begrenzt); Schriften lädt `loadFonts()` nur für das aktive Theme, Texturen lädt der Browser erst, wenn `--texture-background` greift. Der generische Theme-Test ist `e2e/design.spec.ts` (Browser-Werte statt CSS-Parsen) plus `src/design/theme/theme.test.tsx` (Manifest, Rangfolge, Rückfall).
- **Umsetzung (S18):** `WorldProfile.ui_theme: Id | None` (nur Format, kein `schema_version`-Sprung, weil additiv und optional); Startprofile `frontier-fantasy` → `fantasy`, `salvage-station` → `cyberpunk`. Die Vorschau im Formular „Neues Spiel“ ist `ThemePreview` (`src/design/theme/`): ein Kasten mit eigenem `data-theme`, der Rest der Seite bleibt im App-Standard (die Tokens gelten für alles unter `[data-theme]`). Die Anbindung von `worldTheme` an den `ThemeProvider` folgt mit der Kampagnenansicht (S19), weil es vorher keine Seite „in einer Kampagne“ gibt.
- **Umsetzung (S20):** Das Theme der Kampagne setzt jetzt `CampaignLayout` (`src/app/`) für alle Ansichten unter `/campaigns/:id` (Abenteuer, Charakter, Quests), nicht mehr die Abenteuer-Ansicht.
- **Umsetzung (S19):** `SceneView.ui_theme` liefert das Theme des Weltprofils an die Kampagnenansicht; sie meldet es mit `setCampaign({campaignId, worldTheme})` am `ThemeProvider` an und beim Verlassen wieder ab. Die Überschreibung pro Kampagne liegt als Präferenz unter `campaign-theme:<id>` in `localStorage` (Auswahl in der Szenenspalte, `CampaignThemeSelect`). Würfel-Varianten `dice-ink`, `dice-digital`, `dice-phone` (`ThemeEffects.dice`, `DiceReveal`); der Würfelwert ist in jedem Animationsbild lesbar. `TextReveal` hat `animate`, damit beim Öffnen vorhandener Text ohne Effekt erscheint und nur neue Absätze den Effekt bekommen.
- **Grenzen:** Lesbarkeit hat Vorrang vor Atmosphäre (Texturen nie hinter Fließtext). Ergebnisgrade sind in jedem Theme zusätzlich durch Text oder Icon erkennbar. Ein Hell/Dunkel-Modus innerhalb eines Themes ist nicht vorgesehen; jedes Theme ist eine feste, geprüfte Palette.

---

## 7. KI-Provider-Architektur

### 7.1 Konfiguration

Provider-Konfiguration kommt **nur** aus Umgebungsvariablen des Backends. Sie wird nie über die API geschrieben und nie gespeichert.

Jeder Eintrag trägt seinen Key selbst im Feld `api_key` (wie im Format aus dem Auftrag). Es gibt **keine** Key-Variablen pro Anbieter und **keine** Sonderregeln für einzelne Provider (Entscheidung des Nutzers nach B1, ersetzt das frühere `api_key_env`). `AI_PROVIDERS` ist damit selbst ein Geheimnis: Es steht nur in der lokalen `.env`, wird nie geloggt, und die Log-Redaktion registriert beim Start jeden `api_key` daraus.

```dotenv
# Liste der Provider (Reihenfolge = Fallback-Reihenfolge)
AI_PROVIDERS=[{"name":"openrouter","model":"openrouter/google/gemma-4-31b-it:free","api_base":"https://openrouter.ai/api/v1","api_key":"<dein-key>"}]   # nur in .env, nie in Git
# Optional: Zweck → Provider (Default: erster Provider)
AI_ROUTES={"narration":"openrouter","structured":"openrouter","background":"openrouter","image":null}
AI_TIMEOUT_SECONDS=120
AI_MAX_RETRIES=2
AI_MAX_CALLS_PER_TURN=6
AI_BACKGROUND_ENABLED=true
AI_DEBUG_LOG_PROMPTS=false     # Volltext-Prompts nur lokal ins Volume
```

Regeln:

- Der Key steht im Eintrag selbst (`api_key`, `SecretStr`, optional bei keyless-Endpoints). Unbekannte Felder wie das frühere `api_key_env` sind ein Konfigurationsfehler.
- Erlaubte Felder pro Eintrag: `name` (eindeutig), `model` (LiteLLM-Modellstring), `api_base` (optional), `api_key` (optional), `timeout`, `max_concurrency`, `stream` (Pflicht, ohne Standardwert), `extra` (z. B. `temperature`).
- **`stream` (Entscheidung des Nutzers, 2026-10-15; Pflichtfeld, ohne Standardwert und ohne globalen Schalter):** Bei `true` wird jeder Text- und Strukturaufruf des Providers gestreamt; `timeout` misst dann die Stille zwischen zwei Teilen der Antwort, langsame Modelle behalten ihre Verbindung (der NVIDIA-Endpunkt beendet nicht gestreamte Anfragen nach ~5 min, B5). `false` nur für Server ohne Streaming: ganze Antworten, die Live-Erzählung kommt in einem Stück. Beim Fallback gilt die Einstellung des jeweiligen Providers. Bildgenerierung streamt nie. Ersetzt das bisherige Feld `stream` der Anfragen (nur Generierung und Erzählung streamten).
- Ein Fehler in `AI_PROVIDERS` beendet den Start **nicht**. Das Backend startet, `GET /api/v1/health` meldet `ai: "misconfigured"` mit Feldpfad, aber ohne Werte. KI-abhängige Endpunkte antworten mit 503 `ai_unavailable`.
- **Selbstgehostete Anbieter sind vollwertig unterstützt** (Entscheidung E-02). Erlaubt ist alles, was LiteLLM ansprechen kann, zum Beispiel Ollama (`ollama/<modell>`), vLLM, llama.cpp-Server und LM Studio (`openai/<modell>` mit `api_base`). Ein Key ist optional. Beispiel:
  `AI_PROVIDERS=[{"name":"local","model":"ollama/qwen2.5:14b","api_base":"http://host.docker.internal:11434"}]`
- Aus dem Docker-Container heraus erreicht man Dienste auf dem Host über `host.docker.internal`. Unter Linux ist dafür `extra_hosts: ["host.docker.internal:host-gateway"]` in Compose nötig; das wird in Phase I mitgeliefert.
- Die Anwendung **startet und verwaltet** keine Modellserver oder Prozesse. Selbstgehostete Server laufen separat. Grund: Sicherheit (SEC-01) und Container-Grenzen, nicht ein Verbot bestimmter Anbieter.
- Zusätzliche Felder seit S08: `system_prompt_append` und `prefill` (FP-119). Weitere LiteLLM-Optionen (`temperature`, `top_p`, `reasoning_effort`, …) stehen in `extra`; was ein Modell nicht kann, verwirft LiteLLM (`drop_params`). Ohne `api_key` sendet das Gateway den Platzhalter `"none"`, damit LiteLLM nie auf Keys aus `os.environ` zurückgreift. Doppelte Namen und Routen auf unbekannte Provider sind Konfigurationsfehler (`misconfigured`, Feldpfad `AI_ROUTES.<zweck>`); eine Route auf `null` deaktiviert den Zweck.
- Unterschiedliche Fähigkeiten selbstgehosteter Modelle (Kontext, JSON-Treue) fängt die Architektur ab: kein vorausgesetzter JSON-Mode, Reparatur-Retry, kleine Schemas. Für sehr kleine Modelle bleibt TinyBrain (FP-122) als spätere Option.

### 7.2 Interne Schnittstelle

Die Schnittstelle ist bewusst klein:

```python
class AIGateway(Protocol):
    async def complete_text(self, req: TextRequest) -> TextResult: ...
    async def stream_text(self, req: TextRequest) -> AsyncIterator[TextDelta | TextResult]: ...
    async def complete_structured(self, req: StructuredRequest[T]) -> StructuredResult[T]: ...
```

- **`TextRequest`** enthält: `purpose` (narration | structured | background | …), `messages` (Rolle und Inhalt), `system`, `max_tokens`, `temperature`, `timeout`, `turn_id`.
- **`StructuredRequest[T]`** enthält zusätzlich: `schema: type[T]` (ein Pydantic-Modell) und `repair_attempts` (Standard 3 seit S51, wie Legacy `retryAttempts: 3` in `legacy/config.default.yaml:188` mit `PromptRetryPolicy.js:6-16`, BELEGT; vorher 1).
- **Ergebnisse** enthalten: Text oder Modell, `usage` (Tokens und Kosten, soweit LiteLLM sie liefert, sonst `None`), `provider`, `model`, `latency_ms`, `attempts`.
- **Fehler** sind eine einzige Hierarchie `AIError`: `AITimeout`, `AIRateLimited(retry_after)`, `AIUnavailable`, `AIModelNotFound`, `AIEmptyResponse`, `AIInvalidOutput(schema_errors)`, `AICancelled`. Seit S08 ist `AIError` ein `AppError` und wird direkt auf Problem Details abgebildet; `detail` nennt nur Provider und Fehlerart, nie Text des Providers. `AICancelled` folgt mit dem SSE-Abbruch in B5.

Es gibt genau **zwei Implementierungen**: `LiteLLMGateway` (Produktion) und `FakeGateway` (Tests mit skriptbaren Antworten und Fehlern).

**Seit S46** zusätzlich `images_enabled` und `generate_image(ImageRequest) -> ImageResult` (FP-130): nur der als `image` geroutete Provider, LiteLLM `aimage_generation`, nur base64. Ohne Route sind Bilder aus (`images_disabled`, 503).

### 7.3 Fehler, Retries, Kosten

- **Transport-Retries** (Verbindung, 429, 5xx, Timeout): über `litellm.Router` mit `num_retries` = `AI_MAX_RETRIES` und exponentiellem Backoff. `Retry-After` wird beachtet. Danach folgt der nächste Provider der Liste.
- **Umsetzung seit S08:** Das Gateway probiert die Provider selbst der Reihe nach (gerouteter Provider zuerst, dann die Liste), jeweils unter dem Semaphor `max_concurrency` des Providers. LiteLLMs `max_parallel_requests` lehnt überzählige Aufrufe ab, statt sie warten zu lassen, und Router-Fallbacks würden das Limit des Ersatz-Providers umgehen. Retries pro Provider macht weiter der Router; seine Cooldowns sind aus, weil ein Fehler den einzigen Provider einer Einzelplatz-Installation nicht sperren soll. LiteLLM lädt beim Import keine Preisliste aus dem Netz (`LITELLM_LOCAL_MODEL_COST_MAP`) und seit B5 keine `.env` (`LITELLM_MODE=PRODUCTION`; im DEV-Modus kopierte es die nächste `.env` aus Elternverzeichnissen samt Keys in `os.environ`). Seine eigenen Log-Handler werden durch die redigierende JSON-Ausgabe ersetzt (ab WARNING).
- **Format-Retries** (leer, kein JSON, Schemafehler): genau `repair_attempts` Mal. Die Wiederholung bekommt die Validierungsfehler als Feedback, wie `PromptRetryPolicy` im Altprojekt. Danach wird `AIInvalidOutput` geworfen. Seit B8: Eine leere Antwort wird einmal unverändert neu gestellt, ohne einen Reparaturversuch zu verbrauchen (`EMPTY_RETRIES = 1`; sie sagt nichts über das Format). Generierungspläne (`app/ai/schemas/generation.py`) ignorieren Zusatzfelder, statt sie reparieren zu lassen. **S51 (Entscheidung des Nutzers, 2026-10-20):** Mit einem Reparaturversuch scheiterte das neue Spiel mit echten Modellen in 4 von 4 Läufen (z. B. 5 statt höchstens 4 Regionsausgänge im Reparaturversuch); deshalb 3 wie Legacy. Folge: Ein Aufruf kann bis zu 4 Anfragen an den Provider stellen; das Budget `AI_MAX_CALLS_PER_TURN` zählt Gateway-Aufrufe, nicht Versuche. Was beim Anwenden abgelehnt würde, prüfen die Inhaltsprüfungen vorher, damit es in die Reparatur geht statt das Spiel abzubrechen (`thing_problems`: Slot und Attribute von Dingen, auch im Startinventar und bei NPC-Ausrüstung).
- **Kein Retry nach dem Commit.** KI-Aufrufe liegen vor dem Commit, Retries ändern also nie den Zustand doppelt. Zug-IDs sind idempotent: Ein erneutes `POST` mit derselben `client_turn_id` liefert das gespeicherte Ergebnis.
- **Budget** (`ai/budget.py`):
  - höchstens `AI_MAX_CALLS_PER_TURN` Aufrufe pro Zug (Standard 6);
  - Hintergrundprompts nur, wenn `AI_BACKGROUND_ENABLED` gesetzt ist, und nur bei freier Kapazität;
  - pro Provider ein Nebenläufigkeitslimit.
  - Bei überschrittenem Budget wird der optionale Schritt übersprungen und protokolliert, der Zug läuft weiter.
- **Streaming:** Erzähl-Deltas gehen als SSE an den Client. Bricht der Stream ab, wird der Zug **nicht** committet und als `failed` mit Fehlercode gemeldet. Ein Retry ist möglich.
- **Modellfähigkeiten werden nicht vorausgesetzt.**
  - `response_format` mit JSON-Schema wird nur gesetzt, wenn `litellm.supports_response_schema(model)` zutrifft. Andernfalls steht das Schema im Prompt, und der Parser ist tolerant (JSON-Block extrahieren).
  - Native Tool-Calls werden **nicht** benötigt.

### 7.4 Zugablauf: Vorschlag → Validierung → Anwendung

Ein Zug braucht im Normalfall **3 Aufrufe**: deuten, erzählen, Änderungen extrahieren. Legacy brauchte 4–7. Die Plausibilitätsprüfung ist Teil der Deutung.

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
  G-->>T: Intent (validiert)
  T->>D: resolve_check(intent, rng)
  T->>G: stream_text(Narration mit Ergebnis)
  T->>G: complete_structured(ProposedChanges)
  T->>D: validate(proposals) → Commands
  D-->>T: angewandte Änderungen + verworfene (mit Grund)
  T->>R: save(state) atomar
  T-->>C: turn_completed {narration, applied_changes, rejected_changes, rolls}
```

Validierung jedes `ProposedChange`, der Reihe nach:

1. **Parsen:** gegen eine diskriminierte Pydantic-Union, also Typ plus Felder.
2. **Referenzen prüfen:** Die genannten IDs müssen existieren und sichtbar oder erreichbar sein.
3. **Fachregeln prüfen**, zum Beispiel:
   - XP höchstens `rules.max_xp_per_event`;
   - Umstandsmodifikatoren pro Eintrag ±5, Summe ±10;
   - Zeit höchstens `rules.max_minutes_per_turn`;
   - Bedürfnisänderung nur über die Stufen klein/mittel/groß;
   - Disposition nur um `typical_step`;
   - Inventarmengen bleiben erhalten.
4. **In Commands übersetzen.**
5. **Auf eine Kopie des Zustands anwenden.** Erst wenn alles erfolgreich ist, wird die Kopie übernommen.
6. **Persistieren.**
7. **Verworfene Vorschläge** landen im Zugprotokoll und, als Debuginformation, in der Antwort.

Die Grenzwerte sind Startwerte und gehören zu den `CampaignRules`. Mit dem Präfix `!` (Kreativmodus, FP-007) entfällt die Plausibilitäts- und Probenpflicht, **nicht** die Schema- und Referenzvalidierung.

### 7.5 Prompts

- Die Templates aus `legacy/prompts/` werden nach Jinja2 portiert. Das XML-Ausgabeformat wird dabei durch JSON-Schemas ersetzt.
- Jeder Prompt hat einen **Zweck** (`purpose`) für das Routing und das Budget.
- Jeder Prompt hat einen **Snapshot-Test**: Rendern mit fester Fixture. Der Test erkennt unbeabsichtigte Änderungen.
- Banned Tropes, Setting, Prompt-Guidance des Spielers und Lorebook-Einträge sind Bausteine des Basiskontexts.

- **Umsetzung seit S09:** Templates unter `app/ai/prompts/` (`system.j2` für den System-Prompt, `base_context.j2` mit `{% include task %}` für den Nutzer-Prompt, Aufgaben unter `tasks/`). Jinja2 mit `StrictUndefined`, ohne Autoescape. Snapshots in `tests/unit/ai/snapshots/`, neu erzeugt mit `uv run python -m tests.unit.ai.test_prompts`. Das JSON-Schema einer strukturierten Antwort hängt das Gateway an den System-Prompt an; Templates enthalten es nicht.

### 7.6 Sprache und sprachneutrale Daten (ADR-14, TI-15, NF-12)

- **Kampagnensprache:** Jede Kampagne und jedes Weltprofil hat `language` als BCP-47-Code, z. B. `en`, `de`, `fr-CA`. Der Prompt weist das Modell an, **Erzählung, Namen und Beschreibungen** in dieser Sprache zu schreiben.
- **Strukturierte Felder sind sprachneutral.** Die JSON-Schemas der KI-Ausgaben erlauben nur:
  - Zahlen als JSON-Zahlen, keine Strings wie `"1.000"` oder `"3,5"`;
  - Dauern als ganzzahlige Minuten (`minutes: int`), nie als „zwei Stunden“, „until 5pm“ oder „bis Mittag“;
  - Spielzeit als `{day_index, minute}` (Kalenderindex), nie als Datumstext;
  - echte Zeitstempel als ISO 8601 in UTC;
  - Kategorien als englische Enum-Schlüssel (`"difficulty": "hard"`, `"magnitude": "medium"`), unabhängig von der Erzählsprache;
  - Verweise auf Entitäten per ID, nicht per Name. Wo das Modell nur Namen kennt, löst die Domäne sie über Namen und Aliase in der Kampagnensprache auf (FP-054), bei Mehrdeutigkeit wird abgelehnt.
- **Validierung:** Pydantic lehnt lokalisierte Formate ab, z. B. einen String statt `int`. Das löst den normalen Reparatur-Retry aus. Ein Test pro Schema prüft genau das (z. B. `"minutes": "2 Stunden"` → `AIInvalidOutput`).
- **Spielerseitige Eingaben wie „ich warte bis Mittag“** übersetzt der Deutungsschritt in `minutes`. Der Code parst keinen Freitext. Die Legacy-Parser für englische Dauern werden **nicht** portiert.
- **Kalender:** Monats-, Wochentags- und Jahreszeitennamen sind Weltdaten in der Kampagnensprache. Die Rechnung läuft über Indizes. Das Frontend formatiert die Spielzeit aus Indizes und Weltdaten. Echte Datumsangaben (z. B. „zuletzt gespielt“) formatiert `Intl` in der UI-Sprache.
- **Sprachabhängige Listen** (Slopwords, N-Gramme, verbotene Namen, verbotene Tropen) liegen pro Sprache unter `defs/lang/<code>/`. Für Englisch kommen sie aus dem Altprojekt. Fehlt eine Liste für eine Sprache, bleibt der zugehörige Detektor aus und das wird protokolliert. Es wird nicht stillschweigend die englische Liste verwendet.
- **UI-Sprache und Erzählsprache sind unabhängig.** Die UI kann z. B. deutsch sein und die Kampagne englisch.

### 7.7 Prüfung der Modellfähigkeiten

Die Eigenschaften des ursprünglichen Testmodells `google/gemma-4-31b-it:free` über OpenRouter waren **unbestätigt**. Seit S10 ist das Testmodell `nvidia_nim/z-ai/glm-5.3-flash` (NVIDIA-Endpunkt, Entscheidung des Nutzers); seine Fähigkeiten sind per Smoke-Test bestätigt (A-04).

- Die Prüfung erfolgt ausschließlich über opt-in Smoke-Tests (`backend/tests/smoke`, Marker `external_ai`, nur mit `RUN_EXTERNAL_AI_TESTS=1` und einem in `AI_PROVIDERS` konfigurierten Provider).
- Diese Tests laufen erst nach ausdrücklicher Freigabe, siehe Backend-Roadmap B4.
- Ergebnisse stehen in [ai-provider-notes.md](ai-provider-notes.md). Die Smoke-Tests lesen `RUN_EXTERNAL_AI_TESTS` nur aus der Prozessumgebung, nie aus `.env`, damit die normale Suite offline bleibt.
- Seit S09 prüft das Gateway pro Provider einmal beim ersten Aufruf `litellm.supports_response_schema` und `get_supported_openai_params` (in einem Thread, Fehler → „nicht unterstützt“ und Log). Für Ollama fragt LiteLLM dabei den Modellserver unter seiner Standardadresse ab. Nicht unterstützte Optionen aus `extra` werden protokolliert (`ai_params_unsupported`) und verworfen.

---

## 8. Persistenz

### 8.1 Layout im Datenverzeichnis

`DATA_DIR`, im Container `/data`, ist ein benanntes Volume.

```
/data
  campaigns/<campaign_id>/
    campaign.json          # Metadaten: id, name, owner_id, created_at, updated_at, schema_version, last_turn
    state.json             # GameState inkl. Verlauf – atomar geschrieben
    snapshots/<seq>-t<turn>-<reason>.json  # Autosave/Vor-Migration/Vor-Wiederherstellung; rotierend (Default 20)
    turns/<turn_id>.json   # Zugprotokoll (Würfe, angewandte/verworfene Änderungen, KI-Metadaten ohne Prompts)
  world-profiles/<id>.json # Settings/Weltprofile (ab B6, FP-104)
  trash/campaigns/<id>-<ts>/            # gelöschte Kampagnen (seit B2)
  trash/snapshots/<id>/                 # aus der Rotation gefallene Snapshots (seit B2)
  new-game-profiles/<id>.json
  images/<id>.<ext>
```

### 8.2 Schreiben

- **Atomar:** temporäre Datei im selben Verzeichnis schreiben → `flush` + `os.fsync` → `os.replace` → `fsync` des Verzeichnisses.
- **Ein Schreiber pro Kampagne** über einen `asyncio.Lock` im Prozess. Annahme: genau ein Backend-Prozess. Diese Annahme wird im Code mit einem `ponytail:`-Kommentar markiert. Bei mehreren Workern ist ein Datei-Lock oder SQL nötig.
- **Snapshots:** Vor jedem Zug wird der alte `state.json` per Kopie in `snapshots/` rotiert, wenn das Autosave-Intervall erreicht ist. Vor einer Migration wird **immer** ein Snapshot angelegt. Vor einer Wiederherstellung ebenfalls (`pre-restore`), damit sie umkehrbar ist. Ältere Snapshots über der Grenze wandern nach `trash/snapshots/` (nichts wird hart gelöscht).
- **Pfade:** IDs müssen `^[a-z0-9][a-z0-9-]{0,63}$` erfüllen (ULID in Kleinbuchstaben). Alle Pfade werden aus `DATA_DIR` und der validierten ID zusammengesetzt und mit `resolve().is_relative_to(DATA_DIR)` geprüft. Benutzerdefinierte Pfade gibt es nicht.
- **Lesen:**
  - Gespeicherte Dateien werden immer **strikt** validiert (`model_validate_json(..., strict=True)`). Im laxen Modus würde Pydantic `"1.000"` als 1 lesen (TI-15).
  - Vor jedem Schreiben wird der Zustand ebenso strikt zurückgelesen, inklusive Invarianten. Es wird nie etwas gespeichert, das sich nicht wieder laden ließe.
  - Ein ungültiges JSON oder ein Schemafehler führt zur Fehlermeldung `campaign_corrupt` (HTTP 500), mit Angebot, den letzten Snapshot zu laden.
  - Es gibt **keine** automatische Reparatur und **kein** Löschen.

### 8.3 Versionierung und Migration

- `schema_version` ist eine Ganzzahl.
- `migrations.py` enthält eine lineare Liste `(von, nach, funktion)`.
- Eine Migration läuft beim Laden auf einer Kopie, vorher wird ein Snapshot geschrieben.
- Zu jeder Migration gehört ein Test mit Fixture.

### 8.4 Bestehende Daten und Startinhalte (TI-12, NF-13)

- **Befund und Entscheidung F-01:** Es gibt keine Nutzer-Spielstände, die übernommen werden müssen. Ein produktiver Legacy-Import entfällt vorerst (DEFERRED).
- **Testkorpus:** Die 28 Legacy-Spielstände (27 unter `legacy/tests/followup_api_playtest/fixtures/*/save`, dazu `legacy/tests/e2e/fixtures/playthrough_save_start`) werden **nur lesend** von `persistence/legacy_fixtures.py` in Tests geladen. Zweck: Das neue Datenmodell muss realistische Welten mit Hunderten Entitäten abbilden können. Die Felder werden abgeleitet und verbessert, nicht blind übernommen.
- **Startinhalte (NF-13):** 2–3 mitgelieferte Weltprofile und Neues-Spiel-Vorlagen unter `app/domain/content/`. Abgeleitet aus `legacy/defs/`, dem Standardkalender und `legacy/new-game-settings/`, verbessert und in Englisch. Dazu eine deterministische Demo-Kampagne als Fixture für Entwicklung, Tests und E2E. Sie wird mit dem Fake-Provider erzeugt, nicht von Hand geschrieben.

### 8.5 Spätere SQL-Implementierung

`CampaignRepository` hat folgende Methoden:

- `list_campaigns(owner_id)`, `create(id, name, state, owner_id)`, `load(id)`, `save(id, state, expected_version)` (Namen seit B2; `list` würde den Typ `list` verdecken)
- `snapshot(id, reason)`, `list_snapshots(id)`, `restore(id, snapshot_id)`
- `delete(id)`. Diese Methode verschiebt nach `/data/trash`, sie löscht nicht.

Eine SQL-Variante speichert `GameState` zunächst als JSON-Spalte und kann später normalisieren, ohne dass sich die Domäne ändert. `expected_version` ist die optimistische Sperre für Mehrbenutzer-Szenarien.

### 8.6 Backup und Wiederherstellung

- **Backup:** Das Volume `/data` sichern. Der Befehl steht in der README:
  `docker run --rm -v ai_rpg_data:/data -v $PWD:/backup alpine tar czf /backup/data-<ts>.tgz /data`
- **Wiederherstellen** einer Kampagne:
  - über die API: `POST /api/v1/campaigns/{id}/snapshots/{sid}/restore`;
  - vollständig: Volume aus dem Archiv zurückspielen.

---

## 9. API-Verträge

### 9.1 Grundsätze

- **Präfix und Vertrag:** `/api/v1`. Das OpenAPI-Dokument unter `/api/v1/openapi.json` ist die Quelle der Wahrheit. Frontend-Typen werden daraus generiert. Eine Prüfung in der CI erkennt Drift (`openapi-typescript` plus `git diff --exit-code`).
- **Versionierung:** Additive Änderungen sind innerhalb von v1 erlaubt. Ein Breaking Change erzeugt `/api/v2` parallel, v1 bleibt mindestens eine Release-Version erhalten.
- **Fehlerformat** (RFC 9457 Problem Details, erweitert):
  `{"type":"about:blank","title":"…","status":422,"code":"invalid_action","detail":"…","errors":[{"loc":["body","text"],"msg":"…"}],"request_id":"…"}`
  - **Nie** in der Antwort: Stacktraces, Secrets, Provider-URLs mit Key.
  - Feste `code`-Werte: `validation_error`, `not_found`, `conflict`, `pending_choice`, `invalid_action`, `ai_unavailable`, `ai_invalid_output`, `ai_rate_limited`, `campaign_corrupt`, `budget_exceeded`, `internal_error`. Seit B0 zusätzlich: `method_not_allowed` (405), `origin_not_allowed` (403, Origin-Prüfung bei Mutationen), `http_error` (sonstige HTTP-Fehler des Frameworks). Seit S43: `game_master_mode_required` (403, Spielleiter-Werkzeuge ohne Spielleitermodus).
- **Statuscodes:**

  | Code | Bedeutung |
  |---|---|
  | 200 / 201 | Erfolg |
  | 202 | Zug angenommen, Ergebnis per SSE |
  | 404 | nicht gefunden |
  | 409 | Konflikt, ausstehende Auswahl, Zug läuft |
  | 422 | Validierung |
  | 429 | lokales Budget |
  | 503 | KI nicht verfügbar |
  | 500 | unerwarteter Fehler |

### 9.2 Endpunktgruppen (Plan)

Die Felder werden in Phase B5 festgelegt.

| Gruppe | Endpunkte | Features |
|---|---|---|
| System | `GET /health`, `GET /ai/health` (Provider-Namen und Status, **ohne** Keys oder URLs mit Key) | TI-06 |
| Kampagnen | `GET/POST /campaigns`, `GET/PATCH/DELETE /campaigns/{id}`, `GET /campaigns/{id}/snapshots`, `POST …/snapshots`, `POST …/snapshots/{sid}/restore` | FP-100–102, NF-06 |
| Neues Spiel | `POST /campaigns/{id}/new-game` (Charakter, Setting, Start), `GET/POST /new-game-profiles` | FP-047, FP-048 |
| Zug | `POST /campaigns/{id}/turns` (`client_turn_id`, `text`), `GET …/turns/{tid}`, `GET …/turns/{tid}/events` (SSE), `POST …/turns/{tid}/input` (Antwort auf `awaiting_roll`/`awaiting_input`), `POST …/turns/{tid}/cancel`, `POST …/action-suggestions` | FP-001–029 |
| Szene und Welt | `GET …/scene`, `GET …/locations/{lid}`, `GET …/regions/{rid}`, `GET …/map/region`, `GET …/map/world`, `POST …/move`, `GET …/fast-travel/preview`, `POST …/fast-travel` | FP-060–074 |
| Charaktere | `GET …/player`, `GET …/actors/{aid}`, `POST …/player/skills/{s}/increase`, `GET/POST …/player/ability-selection`, `POST …/player/equip`, `GET/POST/DELETE …/party`, `PUT …/player/prompt-guidance` | FP-030–053 |
| Gegenstände | `GET …/things/{tid}`, `POST …/things/{tid}/{give\|drop\|split\|merge}`, `GET/POST …/things/{tid}/container…`, `POST …/craft`, `POST …/npcs/{aid}/trade/{session\|haggle\|commit\|conclude}` | FP-080–086 |
| Story | `GET/POST …/quests…` (bestätigen, bearbeiten, abschließen), `GET …/factions`, `GET …/trackers`, `GET …/story/{mysteries\|scheduled\|summaries}` | FP-090–097 |
| Weltprofile | `GET/POST/PUT/DELETE /world-profiles…`, `POST /world-profiles/{id}/fill` (KI), Kalender | FP-076, FP-070 |
| Regeln | `GET/PUT …/rules` (CampaignRules ohne Secrets) | FP-105, FP-151, FP-167 |
| Spielleitung | `POST …/admin/{commands}`, nur bei `game_master_mode=true` | FP-162 |
| Bilder | `POST …/images/requests`, `GET …/images/jobs/{id}`, `POST …/images/upload`, `GET /images/{id}` | FP-130–133 |

**Umsetzung B5 (S11–S14):** Die Felder stehen im OpenAPI-Dokument (`backend/openapi.json`, Drift-Test). Umgesetzt sind:
- `GET/POST /world-profiles`, `GET/PUT/DELETE /world-profiles/{id}`;
- `GET/POST /campaigns` (POST = neues Spiel, ersetzt `…/new-game`), `GET/PATCH/DELETE /campaigns/{id}`;
- `…/snapshots`, `…/snapshots/{sid}/restore`;
- `…/scene`, `…/player`, `…/locations/{lid}`, `…/regions/{rid}`, `…/quests`, `…/history`;
- `POST …/move`, `POST/DELETE …/exits`;
- `POST …/turns` (202), `GET …/turns/{tid}`, `GET …/turns/{tid}/events`.

Abweichungen sind begründet in der [Backend-Roadmap B5](roadmap/backend.md). Ein zweiter Schreiber bekommt 409, statt zu warten.

**Umsetzung B6 (ab S22):**
- S22: `GET …/calendar`, `GET /world-profiles/calendar/default`, `POST /world-profiles/calendar/generate`; die Szene enthält `weather`.
- S23: `GET …/scheduled-events`; der Zug enthält `events` (geplante und Zufallsereignisse), SSE-Phase `events`.
- S25: Der Zug enthält `attacks` und `npc_turns`; SSE-Ereignis `attack` (`attacker_id`, `target_id`, `die`, `total`, `dc`, `hit`, `damage`, `defeated`), Phase `npc_turns`; `POST …/turns` antwortet 422 `player_dead`, wenn der Spieler tot ist.
- S27: `GET/POST …/party`, `DELETE …/party/{aid}`, `GET/POST …/factions`, `PUT/DELETE …/factions/{fid}`, `PUT …/player/factions/{fid}/standing`.
- S29: `POST …/craft`, `GET …/things/{tid}`, `POST …/things/{tid}/open|move|split`, `POST …/things/merge`.
- S30: `POST …/npcs/{aid}/trade`, `GET …/trade/{sid}`, `POST …/trade/{sid}/haggle|commit|conclude`.
- S32: `POST …/things/{tid}/modules`, `DELETE …/things/{tid}/modules/{mid}`, `POST …/player/implants`, `DELETE …/player/implants/{iid}`; der Zug enthält `spell`.
- S34: `GET …/quest-offers`, `POST …/quest-offers/{qid}`, `POST …/quests/{qid}/objectives/{oid}/complete`, `PUT …/quests/{qid}/paused`, `DELETE …/quests/{qid}`, `GET/POST …/trackers`; der Zug enthält `upkeep`.
- S35: `GET/POST …/player/ability-selection`, `POST …/player/ability-selection/options`, `POST …/player/skills/{sid}/increase`, `POST …/action-suggestions`; Präfixe `#`, `?`, `!` im Zugtext; 409 `pending_choice`.
- S36: `GET/PUT …/player/prompt-guidance`; der Zug enthält `slop`; Hintergrundjobs nach dem Zug (§10).
- S38: `GET …/fast-travel/preview`, `POST …/fast-travel`, `PUT …/locations/{lid}/favorite`, `GET …/map/region`, `GET …/map/world`; `travel` im Zug mit `fast_travel` und `travel_minutes`.
- S40: `GET …/actors/{aid}` (mit `routine` und `journey`).

**Umsetzung B7 (ab S43):**
- S43: `GET/PUT …/rules` (`CampaignRules` pro Kampagne, `GameState.rules`), `POST …/admin/commands` und `GET …/admin/npcs` (nur mit `game_master_mode`, sonst 403 `game_master_mode_required`), `GET …/export?format=json|markdown`, `POST …/turns/{tid}/input`, `POST …/turns/{tid}/cancel`; der Zug enthält `awaiting`; Präfixe `!!`, `@`, `@@`, `@@@` und Würfelsteuerung `<N>`, `<f>` im Zugtext.
- S44: keine neuen Endpunkte. Die Szene zeigt `location.vehicle`; neue KI-Änderungen `vehicle_departs`, `danger_level`, `hide`; `Intent.search`; Bewegungen können feindliche Ankünfte erzeugen (`domain/world/danger.py`, `domain/world/vehicles.py`, `domain/hiding.py`).
- S45: `GET/POST …/lorebooks`, `GET/DELETE …/lorebooks/{lid}`, `PUT …/lorebooks/{lid}/enabled`, `GET …/story/mysteries` und `GET …/story/plot` (Spielleitermodus), `GET …/story/scenes`, `GET …/story/scheduled` (Suche `q`, `offset`, `limit`), `PUT …/locations/{lid}`, `PUT …/regions/{rid}` (Spielleitermodus); Hintergrundjobs `plot` und `mysteries` (§10).
- S46: `GET /images/status`, `GET /images/{image_id}`, `POST …/images/requests` (202), `GET …/images/jobs`, `GET …/images/jobs/{jid}`, `POST …/images/upload?kind=&id=` (Rohdaten), `GET …/things/{tid}/currency-conversion`, `POST …/things/{tid}/convert-to-currency`, `PUT …/npcs/{aid}` (Spielleitermodus); neue Fehlercodes `upload_too_large` (413), `unsupported_media` (415), `images_disabled` (503).
- B8 (S49): `PUT …/calendar` (Spielleitermodus), `GET …/actors/{aid}/points`; Admin-Werkzeug `teleport_thing`; `set_level`/`award_xp` auf NPCs und NPC-`respec_skills` rufen `npc_progression` (Zweck `abilities`); Verlaufseintrag `while-away` (JSON `WhileAway`, in Prompts ausgeblendet); Regionsgenerierung kennt `LocationPlan.vehicles` („large“/„huge“), die Szene `aboard`; `progress_id` an `POST /campaigns` und `…/move` mit `GET /progress/{pid}/events` (TI-14, `app/core/progress.py`); 413 `payload_too_large` ab 16 MiB; Bildjobs in `DATA_DIR/images/jobs.json`.
- S18 (für das Formular „Neues Spiel“): `POST /world-profiles/{id}/character-check` (der Charakter, wie ein neues Spiel ihn anlegen würde: Attribute und Fertigkeiten mit Werten, freie Punkte, Grenzen; speichert nichts, dieselben Regeln wie `POST /campaigns`); Regelfehler mit Feldbezug tragen im 422 `errors` (`loc`, `msg`, `type` = Regelcode), Schemafehler zusätzlich `type` (für die Übersetzung im Frontend); Punkte werden unabhängig von der Reihenfolge der Anfrage verteilt (Senkungen zuerst, BUG-07); schließt der Client `POST /campaigns`, bricht das Backend die Generierung ab und speichert nichts (Antwort 499 `cancelled`, Fortschritt `failed`); `ProgressEvent` steht als Modell in der OpenAPI.
- S19 (für die Abenteuer-Ansicht): `SceneView` enthält `language` (Kampagnensprache, BCP-47) und `ui_theme` (Theme-ID des Weltprofils oder `null`); additiv.
- S20 (für den Charakterbogen): `GET /campaigns/{id}/player/sheet` → `CharacterSheet` (nur lesend, `app/application/character_sheet.py`): effektive Attribute (mit Probenbonus) und Fertigkeiten mit jedem Modifikator (`source`, `origin` = Name von Gegenstand, Effekt oder Ort), maximale Gesundheit, XP-Schwelle, Punktepools, Bedürfnisse mit Spanne und aktueller Schwelle, alle 17 Ausrüstungsplätze, Inventar mit den Dingen. Grund: Das Frontend darf keine Werte berechnen (§6), und `Actor` liefert nur Rohwerte und IDs. `Modifier.origin` ist ein additives Feld mit Standard `""` (nicht persistiert).
- S26 (Kampf-UI): `SceneView.in_combat` (FP-097) und `SceneView.max_health` (Maximum des Spielers und jeder anwesenden Figur, wie im Charakterbogen abgeleitet), damit Lebensbalken nichts rechnen.
- S28 (Gruppe, Fraktionen, NPC-Ansicht): `GET /campaigns/{id}/actors/{actor_id}/sheet` → `CharacterSheet` jeder sichtbaren Figur (versteckte 404), mit `feelings` (Dispositionen gegenüber dem Spieler und Schwellen-Label, für den Spieler leer); `GET /campaigns/{id}/player/standings` → je Fraktion `{faction_id, value, tier}` (erreichte Rufstufe, `reached_tier`).
- S33 (Module, Implantate, Zauber): `CharacterSheet.spells` (`{spell, cost, affordable}`; Kosten aus `spell_cost`, `affordable` aus dem Manabalken wie im Zug) und `CharacterSheet.implant_capacity`.
- S37 (Quests vollständig): `PUT /campaigns/{id}/quests/{quest_id}` ersetzt eine Quest als Ganzes (Spielleitermodus, 403; 404, 422 bei Verweis- oder ID-Fehlern).
- S42 (Weltgeschehen): `GET /campaigns/{id}/world-news?limit=` → `WorldNews` (`items` mit `entry` und `heard`, neueste zuerst; `whereabouts` als letzte Sichtungen; `names` für die genannten IDs), `app/application/world_news.py`.
- S47 (Beziehungsgraph, FP-145): `GET /campaigns/{id}/relationships` → `RelationshipGraph` (`nodes` mit `id`, `name`, `image_id`, `is_player`; `edges` mit `source`, `target`, `label`); nur Figuren, die der Spieler sehen darf, und nur solche mit einer Kante (wie Legacy `buildElements`), `app/application/relationships.py`; additiv.
- S48 (Bilder an Ausgängen, FP-130): `ExitView.image_id` in der Szene, damit die UI das Bild eines Weges ohne weiteren Aufruf zeigt; additiv.
- S50 (F8-Überträge): `GET /campaigns/{id}/turns?limit=` (1–200, Standard 50) → die letzten abgeschlossenen Züge, älteste zuerst, damit der Verlauf Wurfkarten und Änderungen auch für Züge vor dem Öffnen zeigt (FP-140); `TurnRecord.entry_id` und `NpcTurnRecord.entry_id` nennen den Verlaufseintrag mit Erzählung bzw. NPC-Prosa, die UI verknüpft darüber statt über den (wiederholbaren) Text; `AwaitingInput` hat zusätzlich `subject` (Fertigkeit oder Attribut der Probe), `prompt` ist nur noch Grund bzw. Frage der KI statt eines englischen Satzes (F-04); `POST …/move` wird wie ein neues Spiel abgebrochen, wenn der Client die Anfrage schließt (`unless_disconnected`, TI-14). Alles additiv bzw. abwärtskompatibel für die eigene UI.

### 9.3 SSE-Protokoll (Zug)

`GET /api/v1/campaigns/{id}/turns/{tid}/events` liefert `text/event-stream` mit diesen Ereignissen:

| Ereignis | Inhalt |
|---|---|
| `status` | `{phase: "interpreting" \| "rolling" \| "narrating" \| "applying" \| "npc_turns" \| "events" \| "background"}` (`events` seit S23, `npc_turns` seit S25) |
| `roll` | `{check, die, total, dc, outcome}` |
| `attack` | `{attacker_id, target_id, die, total, dc, hit, damage, defeated}` (seit S25) |
| `narration_delta` | `{text}` |
| `awaiting_input` | `{kind: "roll" \| "question", prompt, subject}` (seit S43; `subject` seit S50; Antwort per `POST …/turns/{tid}/input`). Kein Satz des Backends: die UI formuliert, `prompt` ist der Text der KI |
| `turn_completed` | `{turn}`, entspricht der Antwort von `GET …/turns/{tid}` |
| `turn_failed` | `{code, title}` |

Weitere Regeln:

- Ein Heartbeat geht alle 15 Sekunden.
- Bei einem Reconnect liefert `GET …/turns/{tid}` den Endstand. Der Stream ist **nicht** die Wahrheit.
- Hintergrundjobs wie Zusammenfassungen und Plotprompts haben kein eigenes Push-Protokoll. Die UI pollt `GET …/jobs` nur, solange Jobs laufen.

---

## 10. Datenflüsse

- **Neues Spiel** (seit B5 ein einziger Aufruf `POST /campaigns`, ohne `draft`: Gespeichert wird erst nach Erfolg): Formular → Generierungsdienst in kleinen, einzeln geprüften und reparierten Antworten (seit B8: neue Fraktionen nur bei Bedarf, Startregion wie jede Region, Startausstattung mit Fähigkeiten, Gegenständen und Ansehen, dann der Start-Ort) → `state.json` → Intro-Zug (FP-027).
  - Langlaufende Generierung meldet ihren Fortschritt per SSE über denselben Mechanismus wie Züge.
  - Abgebrochene Generierung hinterlässt **keine** halb angelegte Kampagne: Sie bleibt im Status `draft` und kann fortgesetzt oder gelöscht werden.
- **Bewegung:** `POST …/move` → Domäne prüft den Ausgang → ein Stub wird ggf. per Generierung expandiert (KI) → Zeit, Begleiter, fällige Ereignisse (deterministisch) → Commit.
- **Welt-Tick (NF-14, S40 umgesetzt: Tagesabläufe und Bewegung in `AdvanceTime`, `app/domain/world/living.py`; S41: Offscreen-Job in `app/application/background_jobs.py`):**
  - Bei jedem Zeitfortschritt rechnet die Domäne deterministisch weiter: Tagesabläufe, NPC-Bewegung, fällige Ereignisse, Bedürfnisse.
  - Die KI kommt nur für ausgewählte wichtige NPCs ins Spiel, und zwar als Vorschlag. Das läuft über die Hintergrund-Lane, mit Budget und derselben Validierung wie beim Spieler.
  - Ohne KI bleibt die Welt trotzdem lebendig, nur weniger erzählerisch.
- **Hintergrundjobs:** nach dem Commit eines Zuges als `asyncio`-Task. Laden unter dem Lock, KI-Aufrufe **ohne** Lock, Commit wieder unter dem Lock und nur, wenn die Kampagnenversion unverändert ist (Review 2026-10-14). Der Spieler hat Vorrang: Ein neuer Zug bricht den laufenden Job der Kampagne ab, und ein veraltetes Ergebnis wird verworfen (der Job ist beim nächsten Zug wieder fällig). Ein Job-Ergebnis vermischt sich daher **nie** mit einem Zug derselben Kampagne. Umgesetzt seit S36: Szenenzusammenfassungen und Kurzbeschreibungen; seit S41 zuerst die Offscreen-Aktionen wichtiger NPCs (`app/application/background_jobs.py`). Seit S45 danach Plotnotizen (`plot_interval`) und das Aufräumen der Mysteries (`mystery_cleanup_interval`). Seit B8 direkt nach den Offscreen-Aktionen `flesh_out`: NPCs aus `npc_appear` (`Actor.sketch`) bekommen ihre vollen Werte, fünf pro Aufruf. Gezählt werden beantwortete Aufrufe, höchstens `background_calls` pro Zug.

---

## 11. Fehlerbehandlung und Beobachtbarkeit

- **Domänenfehler** sind eigene Exceptions mit `code`. Ein zentraler Handler mappt sie auf Problem Details. Unerwartete Fehler werden mit Stacktrace geloggt, nach außen geht nur `internal_error` mit `request_id`.
- **Logging** in JSON auf stdout mit den Feldern `request_id`, `campaign_id`, `turn_id`, `event`, `duration_ms`.
  - KI-Aufrufe loggen `purpose`, `provider`, `model`, Tokens, Kosten, Latenz, Versuche und Ergebnisstatus.
  - **Kein** Prompt-Volltext, außer bei `AI_DEBUG_LOG_PROMPTS=true`. Dann wird in eine Datei im Volume geschrieben, nie auf stdout.
- **Redaktion:** Ein Logging-Filter ersetzt Werte aller Variablen, deren Name auf `_KEY`, `_TOKEN` oder `_SECRET` endet, sowie `Authorization`-Header durch `***`. Ein Test prüft das mit einem Kanarienwert.
- **Das Zugprotokoll** (`turns/<id>.json`) dient zum Debuggen von Spielentscheidungen: Würfe, DCs, Vorschläge und Ablehnungsgründe.

---

## 12. Sicherheitskonzept

Belegte Legacy-Risiken und ihre Behandlung:

| ID | Legacy-Risiko (BELEGT) | Ziel |
|---|---|---|
| SEC-01 | `POST /api/test-config` startet beliebige Executables über den Bridge-Command aus dem Request-Body. | Es gibt keine Prozessausführung. CLI-Bridges sind ausgeschlossen (FP-120). Der Gesundheitscheck nutzt nur die konfigurierten Provider. |
| SEC-02 | `/config`, `/api/game-config-override` und `/set` können `ai.endpoint`/`apiKey` ändern. Das ermöglicht Key-Exfiltration und SSRF. | Provider kommen nur aus der Umgebung. Keine API schreibt Provider-Konfiguration. `CampaignRules` enthalten keine URL- oder Key-Felder. |
| SEC-03 | Ein Spielstand kann über `gameConfigOverride.yaml` Konfiguration einschleusen. | Der Import ignoriert diese Datei und protokolliert das. Regeln werden nur typisiert übernommen. |
| SEC-04 | Der API-Key wird in `views/config.njk:213` gerendert. | Secrets erscheinen nie in Antworten. Ein Test durchsucht alle Antworten der Integrationssuite nach einem Kanarien-Key. |
| SEC-05 | Log-Viewer und WebSocket sind ohne Authentifizierung, Bind auf `0.0.0.0`. | Port-Bind standardmäßig auf `127.0.0.1`. SSE-Endpunkte prüfen den `Origin` gegen `ALLOWED_ORIGINS`. Kein Prompt-Volltext über HTTP. |
| SEC-06 | Mods laden beliebigen Code per `require`. | Kein Plugin-Mechanismus (EX-01). |

Weitere Maßnahmen:

- Container laufen als Nicht-root.
- Das Dateisystem des Backend-Containers ist bis auf `/data` und `/tmp` schreibgeschützt.
- Uploads: Die Größe ist begrenzt, MIME-Sniffing per Magic Bytes, die Speicherung erfolgt unter einer generierten ID. Umgesetzt seit S46 (`app/persistence/images.py`): 10 MiB, PNG/JPEG/WebP/GIF, Struktur bis zum Endmarker ohne angehängte Daten, Markup-Signaturen werden abgewiesen (Polyglots), ein abweichender `Content-Type` ebenfalls; Auslieferung mit `X-Content-Type-Options: nosniff` und `Content-Security-Policy: default-src 'none'`.
- Abhängigkeiten sind gepinnt (`uv.lock`, `package-lock.json`).
- Vorbereitet für später: CSRF-Schutz und Authentifizierung. Bis dahin gilt die Annahme: lokale Einzelnutzung. Das steht in der README.

**Sicherheitsreview B8 (S49, 2026-10-14):** keine offenen High- oder Critical-Funde.

| Prüfung | Ergebnis |
|---|---|
| Secrets-Scan ohne neue Werkzeuge | `git log --all -- .env` leer (nur `.env.example` ist je getrackt); Key-Muster (`sk-or-v1-…`, `sk-…`, `nvapi-…`, `AIza…`, `ghp_…`, private Schlüssel) per `git grep` in der Arbeitskopie und per `git log -G` über die ganze History: nur Test-Kanarien und Platzhalter. |
| Kanarien in Antworten (SEC-04) | Suiteweit: Jede App mit Fake-KI hat einen Kanarien-Key in `AI_PROVIDERS`, ein ASGI-Wächter in `tests/conftest.py` prüft jede Antwort (Header, Body, über Chunk-Grenzen) und lässt den Test scheitern; Selbsttest `test_the_suite_wide_canary_watch_catches_a_leak`. |
| Pfad-Fuzzing | `test_hostile_path_parameters_on_every_route`: jede Route mit Pfadparametern (OpenAPI), 16 feindliche Werte je Parameter (kodierte `..`, Backslash, absolute Pfade, NUL, 300 Zeichen, Unicode), alle Methoden: kein 5xx, kein Inhalt einer Datei außerhalb von `DATA_DIR`, nichts außerhalb geschrieben. Klartext-`..` erreicht keinen Server (Clients lösen Punktsegmente auf, RFC 3986). |
| Uploads | seit S46: Größe, MIME-Abweichung, Polyglots, kaputte Strukturen, SVG (`tests/api/test_images.py`). |
| SEC-01/SEC-06 | Kein `subprocess`, `os.system`, `eval`, `exec`, `pickle`, unsicheres `yaml.load` oder dynamisches Laden in `app/` (`importlib.resources` liest nur mitgelieferte Daten). |
| SEC-02/SEC-03 | Keine Route liest oder schreibt Provider-Konfiguration; `CampaignRules` ohne URL-/Key-Felder (`extra=forbid`); es gibt keinen Import von Legacy-Spielständen über die API. |
| SEC-05 | uvicorn bindet standardmäßig `127.0.0.1`; Origin-Prüfung für Mutationen und SSE (Tests seit S01/B5). Im Container `0.0.0.0`; Compose veröffentlicht nur das Frontend auf `127.0.0.1:8080`, das Backend gar nicht (S21, `docker compose port`). |
| Low (behoben) | Anfragekörper hatten außer beim Upload kein Größenlimit. Jetzt 413 `payload_too_large` ab 16 MiB angegebener Länge (`test_oversized_request_bodies_are_refused_before_parsing`); der Reverse-Proxy begrenzt in Phase I zusätzlich. |

---

## 13. Docker-Topologie

```mermaid
flowchart LR
  user((Browser)) -- 127.0.0.1:8080 --> fe[frontend<br/>nginx:alpine<br/>/ → dist · /api → backend:8000]
  fe --> be[backend<br/>python:3.12-slim · uvicorn<br/>non-root · healthcheck]
  be --- vol[(volume ai_rpg_data → /data)]
  be -. HTTPS .-> or[(OpenRouter / andere Provider)]
```

- **`compose.yaml` (Produktion, umgesetzt in I1/S21):**
  - `backend`: Image-Ziel `runtime` (nur `.venv` und `app/`, Bytecode beim Build), `env_file: .env` optional (`required: false`) und nur hier, `ALLOWED_ORIGINS` für `127.0.0.1:8080` und `localhost:8080`, Volume `ai_rpg_data:/data` (fester Name, damit die Backup-Befehle ohne Projektpräfix gelten), Healthcheck `GET /api/v1/health` per Python-`urllib` (das Image hat kein curl), `extra_hosts: host.docker.internal:host-gateway`. Kein veröffentlichter Port.
  - `frontend`: `nginx:1.29-alpine` mit eigener `nginx.conf`, `depends_on: backend (service_healthy)`, Port `127.0.0.1:8080:8080`.
  - Beide: Nicht-root (`app` uid 10001, `nginx` uid 101), `read_only: true` mit `tmpfs: /tmp`, `cap_drop: ALL`, `no-new-privileges`, `restart: unless-stopped`.
  - nginx: `/api/` mit `proxy_buffering off` und `proxy_cache off` (SSE), `proxy_read_timeout 1h` (Weltgenerierung bis 600 s pro Aufruf), `client_max_body_size 16m` (wie das Backend); SPA-Fallback auf `index.html`, `/assets/` lange cachebar.
  - **Abweichung:** nginx lauscht im Container auf 8080 statt 80, weil ein Nicht-root-Prozess keine Ports unter 1024 öffnen darf (ohne zusätzliche Capability).
- **`compose.dev.yaml`:**
  - Backend mit `uvicorn --reload` und eingebundenem `backend/app` (nur lesend).
  - Frontend als Vite-Dev-Server (`node:24-alpine`) mit Proxy auf `/api` (`BACKEND_URL=http://backend:8000`), ebenfalls auf `127.0.0.1:8080`; `node_modules` in einem anonymen Volume, getrennt von denen des Hosts. Nur hier läuft `npm ci` als root (Dev).
- **`compose.e2e.yaml`** (neu in S21, Architektur §14): Image-Ziel `e2e` (Abhängigkeiten mit Dev-Gruppe, `tests/`, startet `tests/e2e_server.py` mit Fake-KI), ohne `.env`, eigenes Volume `ai_rpg_e2e_data`, eigener Projektname `ai_rpg_e2e`. Das Ziel `runtime` ist die letzte Stufe und damit der Standard; `tests/` gelangt nur in das Ziel `e2e`.
- **Ohne API-Key:** Alles startet. Die UI zeigt einen Hinweis „KI nicht konfiguriert“. Laden und Ansehen bestehender Kampagnen funktioniert.
- **Secrets:** nur in `.env` zur Laufzeit. Nie im Image, nie als Build-Argument; `.env` steht in beiden `.dockerignore`. Das Frontend-Image baut mit `scripts/check-dist.mjs` (bricht bei Secret-Mustern ab).
- **Befehle:** stehen in der [README](../README.md#docker).

---

## 14. Teststrategie

| Ebene | Werkzeug | Läuft offline? | Inhalt |
|---|---|---|---|
| Domäne (Unit) | pytest | ja | Regeln, Formeln, Commands, Invarianten. Seed-RNG. Property-Tests für Erhaltungsgrößen (`hypothesis`, nur falls Mengen-Tests es brauchen). |
| KI-Format | pytest + FakeGateway | ja | Parser, Schemafehler, Reparatur-Retry, alle `AIError`-Pfade. |
| Proposal-Validierung | pytest | ja | Jede Grenze aus §7.4 und jede Ablehnung. |
| Persistenz | pytest + `tmp_path` | ja | Atomarität (Abbruch-Simulation), Roundtrip, Migrationen, Pfadvalidierung, Laden aller 28 Legacy-Fixtures als Testkorpus. |
| API | pytest + httpx | ja | Verträge, Statuscodes, Fehlerformat, SSE-Sequenz, Redaktion (Kanarien-Key). |
| Szenarien | pytest + FakeGateway | ja | Nachbau der 112 Legacy-Szenarien (`followup_api_playtest/scenarios`) als Paritäts-Akzeptanztests, soweit sie auf übernommene Features zielen. |
| Frontend | Vitest + Testing Library + MSW | ja | Komponenten, Zustände (Laden, Fehler, leer), Formulare. |
| E2E | Playwright gegen Vite und `backend/tests/e2e_server.py` (Standard, Roadmap F2 „Ergebnis (S17)“) oder seit I1 gegen `docker compose` mit `compose.e2e.yaml` (`E2E_BASE_URL=http://127.0.0.1:8080`) | ja | Neues Spiel → Zug → Speichern → Neustart → Laden. |
| Smoke (extern) | pytest `-m external_ai` | **nein**, konfigurierter Provider | Nur bei `RUN_EXTERNAL_AI_TESTS=1`: 1 Text-, 1 Strukturaufruf, 1 vollständiger Zug. Kosten- und Rate-Limit-Hinweis im Testkopf. |

Der Fake-Provider ist nur aktiv, wenn `APP_ENV=test` gesetzt ist **und** `AI_FAKE_SCRIPT` auf eine Datei zeigt. In Produktion ist er nicht aktivierbar. Umgesetzt in S17 als Startskript `backend/tests/e2e_server.py` (prüft beides, liest keine `.env`, leert `AI_PROVIDERS`); `app/` kennt keinen Schalter dafür, und das Produktions-Image (Ziel `runtime`) enthält `tests/` nicht; nur das Testziel `e2e` (S21).

---

## 15. Zukünftige Erweiterbarkeit

| Erweiterung | Jetzt | Später |
|---|---|---|
| Benutzer/Auth | `owner_id="local"` an jeder Kampagne. FastAPI-Dependency `current_user()` liefert einen festen lokalen Nutzer. Alle Repository-Methoden nehmen `owner_id`. | `current_user()` liest die Session bzw. das Token, die Router bleiben unverändert. |
| SQL | Protokoll `CampaignRepository` mit `expected_version`. | `SqlCampaignRepository`. Ein Migrationstool exportiert JSON und importiert es in SQL. |
| Mehrere Kampagnen | Ja, schon jetzt (NF-06). | – |
| Mehrspieler in einer Kampagne | Nicht vorbereitet über `owner_id` hinaus. Fachlich unklar. | Eigenes Konzept nötig. |
| Weitere KI-Provider | Ein Eintrag in `AI_PROVIDERS`, ohne Codeänderung. | – |

Nicht vorgebaut: Rollen und Rechte, Mandanten, Event-Sourcing.

---

## 16. Offene Fragen und Annahmen

Die vollständige Liste mit Empfehlungen steht in der [README](../README.md#entscheidungen). Kurzfassung:

- **A-01** Einzelnutzer, lokal, ein Backend-Prozess.
- **A-02** Die Parität bezieht sich auf das **Verhalten**, nicht auf die API-Form oder das Prompt-Format.
- **A-03** Saves sind höchstens etwa 10 MB groß. Darüber wird der Verlauf in JSONL ausgelagert, das ist ein `ponytail:`-Kommentar im Store.
- **A-04** Fähigkeiten des Testmodells sind unbestätigt (§7.7). **Bestätigt in S10 (2026-10-12)** für das neue Testmodell `nvidia_nim/z-ai/glm-5.3-flash` (Entscheidung des Nutzers; das OpenRouter-Gratis-Modell war durchgehend upstream rate-limitiert): Text, Streaming, JSON-Treue 15/15, Kontext ≥ 30k Tokens, deutsche Erzählung mit kanonischen Feldern. Einschränkungen: Reasoning-Modell mit 22–78 s Latenz pro Aufruf, keine Usage im Stream. Siehe [ai-provider-notes.md](ai-provider-notes.md).
- **Entschieden am 2026-10-11:** E-02 (alle Anbieter inklusive selbstgehosteter), E-04 (Regelfehler korrigieren), F-01 (keine Altdaten; Startinhalte ableiten), F-02 (Module, Implantate, Zauber als Kern), F-04 (Englisch, i18n für Deutsch, mehrsprachige Erzählung). Offen sind nur noch die Defaults zu E-01, E-03, E-05, E-06 und F-06 (Spielleiter-Werkzeuge, früher F-05), siehe README.
