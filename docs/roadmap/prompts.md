# Loop-Prompts pro Phase

> Startprompts zum Kopieren, einer pro Backend-, Frontend- und Integrationsphase.
> Jeder Prompt verweist auf das gemeinsame **Loop-Protokoll** in §1, damit die Regeln nur an einer Stelle gepflegt werden.
> Zuordnung von Phasen zu Sessions: [sessions.md](sessions.md).

## 0. Benutzung

- **Ein Prompt pro neuer Claude-Sitzung.** Kopieren Sie den Block der Phase, die als Nächstes dran ist. Welche das ist, steht in [../progress.md](../progress.md).
- **Große Phasen** (B5, B6, B7) lassen sich auf mehrere Sitzungen verteilen. Dazu die Zeile `SESSIONS:` im Prompt auf einen Teilbereich kürzen, z. B. `SESSIONS: S22, S23, S25`.
- **Reihenfolge B6 und F6:** In `sessions.md` wechseln sich Backend und Frontend ab. Es funktioniert genauso, erst B6 (oder einen Teil davon) und danach die passenden F6-Sessions zu machen. Jede F-Session setzt nur voraus, dass ihre B-Session fertig ist.
- **Commits:** Standardmäßig committet Claude nicht. Wer Commits pro Session möchte, ersetzt im Prompt `COMMITS: nein` durch `COMMITS: ja`. Dann legt Claude nach jeder grün abgeschlossenen Session einen Commit an, aber ohne `push`.
- **Der Prompt ist die Freigabe** für genau die genannten Sessions (`AGENTS.md` §2).

---

## 1. Loop-Protokoll (gilt für jeden Prompt)

### 1.1 Orientierung (einmal pro Sitzung)

1. Lies:
   - `AGENTS.md` und die Bereichsregeln (`backend/AGENTS.md` und/oder `frontend/AGENTS.md`);
   - `docs/progress.md`, zuerst den Abschnitt „Aktueller Stand“ und den neuesten Eintrag;
   - für jede genannte Session: ihre Zeile in `docs/roadmap/sessions.md`, den referenzierten Roadmap-Abschnitt (`docs/roadmap/backend.md` bzw. `frontend.md`), die betroffenen Zeilen in `docs/feature-parity.md` und die dort genannten Legacy-Quellen in `legacy/`;
   - die im Prompt genannten Abschnitte von `docs/architecture.md`.
2. **Eingangsprüfung:** Führe die vollständige Validierung (§1.4) aus.
   - Ist sie nicht grün, repariere nur das, melde es und fahre danach fort.
   - Ist das Problem nicht behebbar, greift Stopp (§1.5).
3. Gib einen kurzen Plan aus: Sessions, Reihenfolge, je Session die Teilaufgaben mit Feature-IDs.

### 1.2 Arbeitsschleife (pro Session)

Wiederhole für jede Teilaufgabe:

1. **Test zuerst.** Schreibe oder erweitere den Test, der das Akzeptanzkriterium prüft:
   - Marker `@pytest.mark.feature("FP-xxx")` bzw. `[FP-xxx]` im Testtitel;
   - gegen Legacy-Verhalten nur, wo es nicht als BUG-xx markiert ist.
2. **Minimal implementieren**, in der vorgesehenen Schicht (Architektur §5 und §6).
3. **Gezielt testen** (nur die betroffenen Tests). Ist ein Test rot, Ursache finden und beheben, dann zurück zu Schritt 3.
4. Nach der Teilaufgabe: kurzer Statussatz und weiter.

Am Ende jeder Session:

5. **Vollständige Validierung** (§1.4). Sie muss vollständig grün sein.
6. **Doku aktualisieren:**
   - `docs/feature-parity.md`: `PLANNED` → `MIGRATED` nur mit grünem Test und Testreferenz;
   - Abweichungen in der Roadmap und Architektur, mit Begründung;
   - README-Status, falls sich am Projektstand etwas ändert;
   - neue Doku-Dateien, die die Session verlangt (z. B. `docs/rules.md`).
7. **`docs/progress.md`:** neuer Eintrag nach der Vorlage in der Datei und „Aktueller Stand“ aktualisieren.
8. **Commit:** Bei `COMMITS: ja` mit der vorgeschlagenen Nachricht committen. Sonst nur den Vorschlag ausgeben.
9. Weiter mit der nächsten Session der Liste.

### 1.3 Arbeitsregeln

- Arbeite nur im Umfang der genannten Sessions. Fällt unterwegs Arbeit für spätere Sessions an, vermerke sie in `progress.md` als Übertrag und setze sie **nicht** um. Gehört sie zu keiner geplanten Session (Verbesserung, neue Funktion, bewusste Vereinfachung), trage sie in `docs/backlog.md` ein.
- `legacy/` ist schreibgeschützt. Es wird nur gelesen. Kein `npm install` darin.
- Keine neuen Abhängigkeiten außerhalb der Architektur. Eine fehlende Abhängigkeit ist ein Stopp (§1.5); die Begründung gehört in Architektur §4.
- Keine Secrets in Code, Tests, Logs, Doku oder Commits. Der Key steht nur in `.env`.
- Keine echten KI-Aufrufe, außer der Prompt erlaubt sie ausdrücklich (nur B4 und I2).
- Keine Tests, die Quelltext per String-Suche ausschneiden. Keine Mock-Daten im Produktcode.
- Wo das Legacy-Verhalten unklar ist, gilt: in den Legacy-Tests, Szenarien und der Doku nachsehen, eine begründete Entscheidung treffen und dokumentieren. Nur wenn Datenintegrität oder Spielgefühl wesentlich betroffen sind, wird gestoppt (§1.5).
- Ehrlich berichten: „Code geschrieben“ heißt nicht „fertig“; übersprungene Tests werden mit Grund genannt.

### 1.4 Validierung

**Backend** (ab B0):

```bash
cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy app && uv run pytest -q
```

**Frontend** (ab F0):

```bash
cd frontend && npm run typecheck && npm run lint && npm test -- --run && npm run build
```

**E2E** (ab F2; braucht ein laufendes Backend mit Fake-KI, das Skript dafür entsteht in F0/F2):

```bash
cd frontend && npm run test:e2e
```

**Docker** (ab I1):

```bash
docker compose build && docker compose up -d && curl -fsS http://127.0.0.1:8080/api/v1/health && docker compose down
```

Gibt es einen der Befehle noch nicht, weil er erst in dieser Phase entsteht, ist er Teil der Arbeit. Bis dahin wird er als „noch nicht vorhanden“ berichtet, nicht übersprungen.

### 1.5 Stopp-Bedingungen

**Sofort anhalten und berichten**, ohne weiterzumachen, wenn:

- dieselbe Ursache nach **3** ernsthaften Lösungsversuchen weiter rote Tests erzeugt;
- eine neue Abhängigkeit, eine Umfangsänderung oder eine Abweichung von der Architektur nötig wäre;
- ein destruktiver Schritt nötig wäre (Daten löschen, Format ohne Migration ändern, Git-History ändern);
- ein echter KI-Aufruf ohne Freigabe nötig wäre;
- eine Produktentscheidung mit wesentlichem Einfluss offen ist.

Der Bericht enthält: Was ist der Stand, was blockiert, welche Optionen gibt es, und eine Empfehlung.

### 1.6 Abschlusskriterium der Phase und Abschlussbericht

Die Phase ist **erst dann** abgeschlossen, wenn:

1. alle Sessions der Liste gemäß §1.2 abgeschlossen sind;
2. die vollständige Validierung grün ist (Zahlen nennen);
3. jedes Akzeptanzkriterium der Phase aus der Roadmap mit Nachweis abgehakt ist (Testname oder Befehl plus Ergebnis);
4. die Definition of Done der Roadmap erfüllt ist;
5. `progress.md`, `feature-parity.md` und README aktuell sind.

**Abschlussbericht** (danach anhalten):

- Erledigte Sessions.
- Testzahlen pro Suite.
- Geänderte Paritätsstatus.
- Abweichungen von der Planung.
- Offene Punkte und Überträge.
- Commit-Vorschläge bzw. angelegte Commits.
- Nächste Phase bzw. Session.

---

## 2. Backend-Phasen

### B0 – Backend-Gerüst

```text
PHASE: B0 – Backend-Gerüst
SESSIONS: S01
COMMITS: nein

MISSION
Lege das lauffähige Fundament des Python-Backends: Projektstruktur, Konfiguration aus der Umgebung,
einheitliches Fehlerformat, JSON-Logging mit Secret-Redaktion, Health-Endpunkt, Test- und Lint-Infrastruktur,
minimales Dockerfile. Noch keine Spiellogik.

LIES ZUSÄTZLICH
- docs/architecture.md §3 (ADRs), §4, §5, §9.1, §11, §12
- docs/roadmap/backend.md „B0“
- .env.example (Variablennamen; Werte aus .env nie ausgeben)

UMFANG
TI-01, TI-06, TI-13. Python 3.12 via uv (Version in pyproject festlegen), FastAPI, Pydantic v2,
pydantic-settings, pytest, httpx, ruff, mypy. Nur diese Abhängigkeiten.

PHASENSPEZIFISCHE PRÜFUNGEN
- uv run uvicorn app.main:app startet; GET /api/v1/health → 200 mit {status, version, data_dir_writable, ai}
- Start ohne .env möglich (ai: "unconfigured")
- 404/422 im Problem-Details-Format mit code und request_id
- Kanarien-Test: ein Test-Key in AI_PROVIDERS erscheint in keinem Log-Output
- Import-Regel-Test: app.domain importiert weder fastapi, litellm noch os/time/random
- docker build backend erfolgreich

ABSCHLUSS
Gemäß Loop-Protokoll §1.6 in docs/roadmap/prompts.md.

Arbeite nach dem Loop-Protokoll in docs/roadmap/prompts.md §1.
```

### B1 – Domänenkern: Regeln und Charaktere

```text
PHASE: B1 – Domänenkern: Regeln & Charaktere
SESSIONS: S02, S03, S04
COMMITS: nein

MISSION
Baue die deterministischen, I/O-freien Spielregeln als reine Python-Domäne: Würfel, Formeln, Proben,
Ergebnisgrade, Charakterwerte, Gesundheit, XP/Level, Statuseffekte, Bedürfnisse, Inventar-/Ausrüstungsregeln,
Kampfformeln. Legacy-Regelfehler BUG-01 bis BUG-07 werden korrigiert (Entscheidung E-04).

LIES ZUSÄTZLICH
- docs/architecture.md §5 (domain), ADR-13
- docs/roadmap/backend.md „B1“
- docs/feature-parity.md §1 (FP-003/004), §2, §14 (BUG-Liste)
- legacy/: server.js resolveActionOutcome (~11299) und classifyOutcomeMargin (~11116),
  utils/*-formulas.js, utils/formula-utils.js, nunjucks_dice.js, Player.js (Attribute, XP, Health,
  Need-Bars), StatusEffect.js, status_effect_list.js, defs/*.yaml, config.default.yaml „formulas“,
  sowie die als VERIFIED gelisteten Legacy-Tests als Quelle für Testfälle

UMFANG
S02: FP-003, FP-004, TI-04, BUG-01/04/05 – Seed-RNG, sicherer Formelparser (kein eval), Proben, DCs, docs/rules.md
S03: FP-030–033, FP-035, FP-036, BUG-02/03/06/07
S04: FP-037–039, FP-042, FP-043, FP-095 (nur Formeln)
defs/*.yaml werden nach backend/app/domain/defs/ KOPIERT (Herkunft im Dateikopf).

PHASENSPEZIFISCHE PRÜFUNGEN
- uv run pytest --cov=app/domain/rules --cov=app/domain/characters --cov-fail-under=90
- mypy --strict für app/domain fehlerfrei
- Regressionstests für jeden korrigierten BUG
- Property-Tests: Inventarmengen bleiben erhalten, Zeit läuft monoton
- docs/rules.md beschreibt jede Formel inkl. Abweichung vom Legacy-Verhalten

ABSCHLUSS
Gemäß Loop-Protokoll §1.6 in docs/roadmap/prompts.md.

Arbeite nach dem Loop-Protokoll in docs/roadmap/prompts.md §1.
```

### B2 – Spielzustand, Persistenz, Legacy-Testkorpus

```text
PHASE: B2 – Spielzustand, Persistenz, Legacy-Testkorpus
SESSIONS: S05, S06, S07
COMMITS: nein

MISSION
Leite das vollständige Spielzustandsmodell aus dem Altprojekt ab und verbessere es (inkl. Module, Implantate,
Zauber und Kampagnensprache). Speichere es atomar und versioniert. Beweise mit den 28 Legacy-Spielständen,
dass das Modell echte Welten abbildet.

LIES ZUSÄTZLICH
- docs/architecture.md §5, §7.6 (sprachneutrale Typen), §8 komplett, ADR-06, ADR-07, ADR-15
- docs/roadmap/backend.md „B2“
- docs/feature-parity.md §3–§6, §11a, §15
- legacy/docs/api/serialization.md, Utils.js writeSerializedGameState/loadSerializedGameState,
  toJSON/fromJSON von Player, Location, Region, LocationExit, Thing, Quest, Faction;
  legacy/docs/mods/modules.md, legacy/docs/classes/ActorAttachmentSystem.md, legacy/modding/*.js
- Fixtures: legacy/tests/followup_api_playtest/fixtures/*/save, legacy/tests/e2e/fixtures/playthrough_save_start

UMFANG
S05: GameState + Entitätsmodelle + Invarianten + docs/data-model.md (Datenteil FP-060–097, FP-180–182, TI-15)
S06: json_store (atomar), CampaignRepository, Snapshots, Trash, Migrationen (FP-100–102, TI-02, TI-11, NF-06)
S07: legacy_fixtures (nur Tests) + Modell-Lücken schließen (TI-12)

PHASENSPEZIFISCHE PRÜFUNGEN
- Roundtrip state → JSON → state identisch
- Abbruch-Simulation vor os.replace hinterlässt alten Stand intakt
- Pfad-Angriffe (../, absolute Pfade, Unicode-Tricks) abgewiesen
- 28/28 Legacy-Spielstände geladen; Entitätszahlen = metadata.json; Quell-Hashes vorher == nachher
- Kein Test schreibt außerhalb tmp_path
- docs/data-model.md listet jede bewusste Abweichung vom Legacy-Modell

ABSCHLUSS
Gemäß Loop-Protokoll §1.6 in docs/roadmap/prompts.md.

Arbeite nach dem Loop-Protokoll in docs/roadmap/prompts.md §1.
```

### B3 – KI-Gateway (offline)

```text
PHASE: B3 – KI-Gateway (offline)
SESSIONS: S08, S09
COMMITS: nein

MISSION
Baue die austauschbare, sichere KI-Schicht über LiteLLM: Provider-Konfiguration (extern und selbstgehostet),
Fehlerhierarchie, Retries, Fallback, Budget, strukturierte Ausgaben mit Reparatur-Retry, Jinja2-Basisprompts,
Fake-Gateway. Komplett offline getestet – KEIN echter Provider-Aufruf.

LIES ZUSÄTZLICH
- docs/architecture.md §7 komplett (inkl. §7.6 Sprache), §11, §12, ADR-03, ADR-04, ADR-05
- docs/roadmap/backend.md „B3“
- docs/feature-parity.md §7
- legacy/LLMClient.js (chatCompletion ~5701, Retry-/Timeout-Logik), legacy/PromptRetryPolicy.js,
  legacy/LLMCompletionCassette.js, legacy/prompts/base-context.xml.njk und _includes/player-action.njk

UMFANG
S08: FP-110–112, FP-114, TI-05 – providers.py, LiteLLMGateway, AIError-Hierarchie, FakeGateway, GET /api/v1/ai/health
S09: FP-113, FP-115–117, FP-119, FP-125, TI-09, TI-10, TI-15 – complete_structured, Reparatur-Retry, budget.py, Prompts
Neue Abhängigkeiten: litellm, jinja2 (Versionen pinnen).

PHASENSPEZIFISCHE PRÜFUNGEN
- Netzwerkzugriffe in der Suite blockiert (Test schlägt fehl, falls doch einer passiert)
- Je ein Test für: Timeout, 429 mit Retry-After, 5xx, Verbindungsfehler, Modell nicht gefunden, leere Antwort,
  kein JSON, Schemafehler, Stream-Abbruch, Fallback auf zweiten Provider, Budget überschritten
- Selbstgehostete Konfiguration (ollama/…, openai/… mit api_base, ohne Key) wird korrekt geparst
- Schemas lehnen lokalisierte Werte ab ("2 Stunden", "1.000", Datumstext)
- Kanarien-Key erscheint weder in Logs, Exceptions noch /ai/health

ABSCHLUSS
Gemäß Loop-Protokoll §1.6 in docs/roadmap/prompts.md.

Arbeite nach dem Loop-Protokoll in docs/roadmap/prompts.md §1.
```

### B4 – Externer KI-Smoke-Test (echte Aufrufe)

```text
PHASE: B4 – Externer KI-Smoke-Test
SESSIONS: S10
COMMITS: nein
FREIGABE EXTERNE KI: JA – höchstens ca. 35 Aufrufe gegen den in .env konfigurierten Provider.

MISSION
Beweise mit echten Aufrufen, dass die KI-Schicht funktioniert, und dokumentiere die tatsächlichen Fähigkeiten
des Testmodells (Verfügbarkeit, JSON-Treue, Kontext, Latenz, Rate-Limits, Mehrsprachigkeit).

LIES ZUSÄTZLICH
- docs/architecture.md §7.6, §7.7
- docs/roadmap/backend.md „B4“

UMFANG
tests/smoke/ (Marker external_ai, nur mit RUN_EXTERNAL_AI_TESTS=1), docs/ai-provider-notes.md.
Smoke: Text, strukturiert (mit/ohne response_format), Streaming, Kontext 8k/16k/32k (Abbruch bei Fehler),
ein Zug mit Kampagnensprache de (Erzählung deutsch, strukturierte Felder kanonisch).

PHASENSPEZIFISCHE PRÜFUNGEN
- RUN_EXTERNAL_AI_TESTS=1 uv run pytest -m external_ai → Ergebnis vollständig dokumentiert
- Normale Suite (uv run pytest) bleibt offline und grün; Smoke-Tests dort "skipped" mit Grund
- docs/ai-provider-notes.md enthält keine Secrets; Annahme A-04 in architecture.md aktualisiert
- Bei Modellproblemen: STOPP mit Empfehlung (anderes Modell / Prompt-Vereinfachung), nicht selbst wechseln

ABSCHLUSS
Gemäß Loop-Protokoll §1.6 in docs/roadmap/prompts.md.

Arbeite nach dem Loop-Protokoll in docs/roadmap/prompts.md §1.
```

### B5 – Kernschleife (P0) und API v1

```text
PHASE: B5 – Kernschleife & API v1
SESSIONS: S11, S12, S13, S14
COMMITS: nein

MISSION
Mach das Spiel über die API spielbar: KI-Vorschläge werden validiert und atomar angewendet, die Welt wird
generiert (inkl. Startprofile und Demo-Kampagne), neues Spiel, Bewegung, und die Zug-Pipeline
Deuten → Probe → Erzählen → Extrahieren mit SSE, Idempotenz und Zugprotokoll.

LIES ZUSÄTZLICH
- docs/architecture.md §7.4, §7.5, §7.6, §8.4, §9 komplett, §10
- docs/roadmap/backend.md „B5“
- docs/feature-parity.md §1, §3 sowie Zeilen FP-027, FP-047, FP-090, NF-12, NF-13
- legacy/api.js /api/chat (~26056–30330), Events.js (XML-Event-Schema ~3960–4060),
  legacy/prompts/_includes/events-xml-schema.njk, Generator-Prompts (region-, location-, npc-, thing-),
  legacy/new-game-settings/*/settings.json, legacy/tests/followup_api_playtest/scenarios/cross-region/

UMFANG
S11: FP-012, FP-013, TI-03 – Commands, ProposedChange, CampaignRules, atomare Anwendung
S12: FP-060–062, FP-076, FP-080, FP-089, FP-104, NF-13 – Generierung, Stub-Expansion, Startinhalte
S13: FP-027, FP-047, FP-063, FP-064, NF-12 – Kampagnen-API, neues Spiel, Bewegung, Intro
S14: FP-001, FP-002, FP-016, FP-090 (Basis) – Zug-Pipeline, SSE, Idempotenz

PHASENSPEZIFISCHE PRÜFUNGEN
- Pro ProposedChange-Typ: gültig / ungültige Referenz / Grenzverletzung / Typfehler
- Integrationstest (FakeGateway): neues Spiel → 3 Züge (1 mit Probe, 1 abgelehnt) → Bewegung zu Stub →
  speichern → neu laden → weiterspielen
- Doppelte client_turn_id → genau ein Zug; Stream-Abbruch → Zug failed, Zustand unverändert
- ≤ 3 KI-Aufrufe pro normalem Zug (aus Zugprotokoll gemessen)
- Szenarien REG-1 bis REG-6, ALT-8, ALT-9 nachgebaut
- OpenAPI vollständig beschrieben; README-Abschnitt „Spielen über die API“ per curl reproduzierbar

ABSCHLUSS
Gemäß Loop-Protokoll §1.6 in docs/roadmap/prompts.md.

Arbeite nach dem Loop-Protokoll in docs/roadmap/prompts.md §1.
```

### B6 – Große Spielsysteme und Lebendige Welt

```text
PHASE: B6 – Große Spielsysteme & Lebendige Welt
SESSIONS: S22, S23, S25, S27, S29, S30, S32, S34, S35, S36, S38, S40, S41
COMMITS: nein
(Empfehlung: auf 3–4 Sitzungen verteilen, z. B. S22–S27 | S29–S34 | S35–S38 | S40–S41)

MISSION
Bring alle großen Systeme auf Parität und baue die Lebendige Welt: Zeit/Tag-Nacht/Jahreszeiten/Wetter,
Ereignisse, Kampf und NPC-Züge, Party/Dispositionen/Beziehungen/Fraktionen, Behälter/Crafting/Handel,
Module/Implantate/Zauber, Quests vollständig, Präfixe und Fähigkeitswahl, Erzählqualität, Schnellreise,
NPC-Tagesabläufe und -Ziele.

LIES ZUSÄTZLICH
- docs/architecture.md §7.4, §7.6, §10 (Welt-Tick)
- docs/roadmap/backend.md „B6“ (Teilpakete a–l)
- je Session: Zeilen in docs/feature-parity.md und die dort genannten Legacy-Quellen + Legacy-Tests
- legacy/tests/followup_api_playtest/scenarios/<bereich>/ als Akzeptanzvorlage
- für S32: legacy/docs/mods/modules.md, legacy/docs/classes/ActorAttachmentSystem.md, legacy/modding/*.js
- für S40/S41: NF-14 in docs/feature-parity.md, legacy/prompts/_includes/offscreen-npc-activity-*.njk

UMFANG
Gemäß Features-Spalte der Sessions in docs/roadmap/sessions.md. Korrigiert BUG-08, -09, -12, -13, -14.

PHASENSPEZIFISCHE PRÜFUNGEN
- Pro Session die Legacy-Szenarien des Bereichs nachgebaut (TIME-*, EVENT-*, COMBAT-*, REL-*, FAST-*, NEED-*, PROG-*)
  oder begründet, warum nicht anwendbar
- Hintergrundjobs und NPC-Offscreen-Aktionen überschreiten das KI-Budget nie (Test)
- NPC-Simulation mit festem Seed reproduzierbar; Bewegung kostet Reisezeit; offscreen-Vorschläge laufen
  durch dieselbe Validierung wie Spieleraktionen
- Sprachlisten en + de vorhanden; fehlende Sprache → Detektor aus (Test)

ABSCHLUSS
Gemäß Loop-Protokoll §1.6 in docs/roadmap/prompts.md (bei Teilbereich: Abschluss für die genannten Sessions).

Arbeite nach dem Loop-Protokoll in docs/roadmap/prompts.md §1.
```

### B7 – Weitere Systeme, Spielleitung, Bilder

```text
PHASE: B7 – Weitere Systeme, Spielleitung, Bilder
SESSIONS: S43, S44, S45, S46
COMMITS: nein

MISSION
Schließe die restliche Backend-Parität: Spielleitermodus mit Admin-Commands und Slash-Befehlen, Fahrzeuge,
Gefahr und feindliche Ankünfte, versteckte NPCs, Story-Tools, Mysteries, Plot-Hintergrundprompts, Lorebooks,
Bildgenerierung über konfigurierbare Provider.

LIES ZUSÄTZLICH
- docs/architecture.md §9.2 (Spielleitung, Bilder), §12 (Uploads)
- docs/roadmap/backend.md „B7“
- docs/feature-parity.md §8, §10 und die Zeilen der Session-Features
- legacy/slashcommands/*.js, legacy/VehicleInfo.js, legacy/LocationDanger.js,
  legacy/LocationHostileArrivalService.js, legacy/lorebook.js, legacy/MysteryBox.js, legacy/MysteryThread.js,
  legacy/NanoGPTImageClient.js, legacy/OpenAIImageClient.js

UMFANG
Gemäß sessions.md S43–S46. Korrigiert BUG-10. Ohne Bild-Provider ist das Bild-Feature sauber deaktiviert.

PHASENSPEZIFISCHE PRÜFUNGEN
- Alle Admin-/Mutations-Werkzeuge ohne Spielleitermodus → 403 (Test je Route)
- Upload: zu groß, falscher MIME, Polyglot-Datei abgewiesen
- Lorebook-Matching mit Wortgrenzen und Budget getestet
- Szenarien TIME-5, HIDE-* nachgebaut
- Keine automatischen Bildgenerierungen im Hintergrund

ABSCHLUSS
Gemäß Loop-Protokoll §1.6 in docs/roadmap/prompts.md.

Arbeite nach dem Loop-Protokoll in docs/roadmap/prompts.md §1.
```

### B8 – Härtung und Paritätsabnahme Backend

```text
PHASE: B8 – Härtung & Paritätsabnahme Backend
SESSIONS: S49
COMMITS: nein

MISSION
Weise nach, dass das Backend vollständig, sicher und dokumentiert ist. Keine neuen Features
außer den Paritätslücken der Arbeitsliste B8 (A), die zum Altprojekt gehören.

LIES ZUSÄTZLICH
- docs/architecture.md §12 (SEC-01 bis SEC-06)
- docs/roadmap/backend.md „B8“, vor allem „Arbeitsliste B8“ (A, B, C, D)
- docs/feature-parity.md komplett
- docs/reports/2026-10-14-B7-spielleitung-systeme-bilder.md §5

UMFANG
Zuerst die Arbeitsliste B8 abarbeiten: A (B8-01 bis B8-09, je mit Test), B (B8-10 bis B8-16,
umsetzen oder begründet DEFERRED). Danach Security-Review (Secrets-Scan über das Repo inkl.
Git-History – .env ausgenommen, aber sicherstellen, dass .env nie committet wurde; ohne neue
Werkzeuge; Kanarien-Suche in allen Antworten der Integrationssuite; Pfad-Fuzzing; Upload-Tests),
Paritätsabgleich jeder FP-Zeile (C), Performance-Messung, volle Suite auch im Linux-Container (D).
Keine externen Smoke-Tests (eigene Freigabe).

PHASENSPEZIFISCHE PRÜFUNGEN
- git log --all -- .env ist leer; kein Key-Muster in getrackten Dateien
- Jede FP-Zeile P0–P2: MIGRATED (mit Testreferenz) oder DEFERRED/EXCLUDED (mit Begründung);
  ist der Rest reine Oberfläche: „Backend MIGRATED, UI → Sxx“ mit Testreferenz
- Jeder Punkt B8-01 bis B8-16 erledigt oder begründet eingetragen
- Zuglatenz mit Fake-KI < 200 ms ohne KI-Zeit; 4-MB-Spielstand schreiben < 100 ms
- Keine offenen High/Critical-Funde

ABSCHLUSS
Gemäß Loop-Protokoll §1.6 in docs/roadmap/prompts.md.

Arbeite nach dem Loop-Protokoll in docs/roadmap/prompts.md §1.
```

---

## 3. Frontend-Phasen

### F0 – Frontend-Gerüst

```text
PHASE: F0 – Frontend-Gerüst
SESSIONS: S15
COMMITS: nein

MISSION
Lege das React/TypeScript/Vite/Tailwind-Projekt an, mit strikter Typisierung, i18n (en/de), aus OpenAPI
generiertem API-Client, SSE-Client und vollständiger Test-Infrastruktur. Noch keine Feature-Screens.

LIES ZUSÄTZLICH
- frontend/AGENTS.md komplett
- docs/architecture.md §4 (Frontend), §6, §9.1, §9.3, ADR-08 bis ADR-10, ADR-14
- docs/roadmap/frontend.md „F0“

UMFANG
TI-07, NF-12 (UI-Gerüst). React 18, TS strict, Vite (Proxy /api → Backend), Tailwind, TanStack Query,
React Router, i18next/react-i18next, Vitest + Testing Library + MSW (nur Tests), Playwright,
openapi-typescript (npm run generate:api). Node-Version in .nvmrc.

PHASENSPEZIFISCHE PRÜFUNGEN
- npm run build erfolgreich; generierte Typen kompilieren; generate:api erzeugt keinen Diff
- client.ts getestet für 422 (Feldfehler), 409 pending_choice, 503 ai_unavailable, Netzwerkfehler
- sse.ts getestet für Abbruch → GET-Endstand
- i18n: Schlüsselgleichheit en/de per Test; Lint gegen fest eingebaute JSX-Texte aktiv
- Prüfskript: dist/ enthält keine Kanarienwerte, kein "OPENROUTER", kein "sk-or-"

ABSCHLUSS
Gemäß Loop-Protokoll §1.6 in docs/roadmap/prompts.md.

Arbeite nach dem Loop-Protokoll in docs/roadmap/prompts.md §1.
```

### F1 – Designsystem

```text
PHASE: F1 – Designsystem
SESSIONS: S16
COMMITS: nein

MISSION
Schaffe ein atmosphärisches, hochwertiges und zugängliches Designfundament für eine TTRPG-Anwendung
(kein Admin-Dashboard-Look) mit austauschbaren Themes je Setting (Entscheidung F-05): Theme-System,
drei Themes, Typografie, Primitives, Zustandskomponenten, Effekt-Grundlage, Demo-Seite.

LIES ZUSÄTZLICH
- frontend/AGENTS.md §4 (Designsystem), §7, §8
- docs/architecture.md §6.1 (Themes)
- docs/vision.md §7 (UX- und Designprinzipien)
- docs/roadmap/frontend.md „F1“

UMFANG
Theme-System: semantische Pflicht-Tokens (Flächen, Text, Akzente Aktion/Hervorhebung/KI, Semantik,
Ergebnisgrade, Schriftrollen, Radien, Schatten, Textur, Motion mit prefers-reduced-motion), data-theme am
<html>, ThemeProvider (Rangfolge: Kampagnen-Überschreibung vor Weltprofil (optional) vor App-Standard,
stiller Rückfall), Registry
src/themes/index.ts. Themes fantasy (Nacht/Tinte/Pergament, Glut/Gold, Arkan), cyberpunk (Bildschirm,
Neon, Terminal-Schrift) und journal („Tagebuch“, Gegenwart, Notizbuch/Smartphone), je eigener Ordner mit
tokens.css, Schriften (@fontsource, Auswahl je Theme begründen und in frontend/AGENTS.md eintragen),
Texturen und theme.ts. Effekt-Varianten in src/design/effects/ (Text: ink/typewriter/message;
Hervorhebung: glow-arcane/glow-neon/marker). Primitives (Button, Panel, Dialog/Tabs/Tooltip/Popover via
Radix, Badge, Meter, Toast), Skeleton, EmptyState, ErrorState, InlineFieldError, Dev-Route /_design mit
Theme-Umschalter, Anleitung „Theme anlegen/entfernen“ in frontend/AGENTS.md.

PHASENSPEZIFISCHE PRÜFUNGEN
- Tastatur-Tests: Dialog (Fokusfalle, Escape, Fokus-Rückgabe), Tabs (Pfeiltasten)
- Generischer Theme-Test für jedes registrierte Theme: Pflicht-Tokens vollständig, Kontrast aller
  Text-Token-Paare ≥ 4.5:1, axe auf /_design ohne serious/critical
- Kein Farbwert und kein Theme-Name in Komponenten
- Nachweis im Bericht: ein Test-Theme per Ordner + Registry-Zeile angelegt und wieder entfernt, sonst
  keine Datei geändert
- Meter hat Text-Alternative; Ergebnisgrade nie nur über Farbe

ABSCHLUSS
Gemäß Loop-Protokoll §1.6 in docs/roadmap/prompts.md.

Arbeite nach dem Loop-Protokoll in docs/roadmap/prompts.md §1.
```

### F2 – App-Shell, Kampagnen, Diagnose

```text
PHASE: F2 – App-Shell, Kampagnen, Diagnose
SESSIONS: S17
COMMITS: nein

MISSION
Baue Navigation, globale Fehlerbehandlung und die Kampagnenverwaltung gegen das echte Backend, inklusive
Snapshots, KI-Status und Sprachumschalter. Richte die E2E-Umgebung (Backend mit Fake-KI) ein.

LIES ZUSÄTZLICH
- frontend/AGENTS.md §5–§7
- docs/architecture.md §8.6, §9.2 (Kampagnen, System)
- docs/roadmap/frontend.md „F2“

UMFANG
FP-100/101 (UI), FP-152 (als Diagnose-Ansicht), NF-06. Routing, ErrorBoundary, Toasts, Kampagnenliste mit
Leerzustand, Löschen mit Bestätigung (Papierkorb), Snapshots wiederherstellen, Banner „KI nicht konfiguriert“,
UI-Sprachumschalter. E2E-Skript, das Backend mit APP_ENV=test und AI_FAKE_SCRIPT startet.

PHASENSPEZIFISCHE PRÜFUNGEN
- Jede Ansicht: Laden/Fehler (mit request_id)/Leer/Erfolg getestet
- E2E: Kampagne anlegen → Reload → vorhanden; Wiederherstellen eines Snapshots
- Alles per Tastatur bedienbar; axe ohne serious/critical

ABSCHLUSS
Gemäß Loop-Protokoll §1.6 in docs/roadmap/prompts.md.

Arbeite nach dem Loop-Protokoll in docs/roadmap/prompts.md §1.
```

### F3 – Neues Spiel und Weltprofil

```text
PHASE: F3 – Neues Spiel & Weltprofil
SESSIONS: S18
COMMITS: nein

MISSION
Ermögliche den Start eines neuen Abenteuers: Weltprofil wählen (mitgelieferte Startprofile) oder anlegen,
Charakter erstellen, Punkte verteilen, Kampagnensprache wählen, Generierung mit Fortschritt verfolgen.

LIES ZUSÄTZLICH
- docs/roadmap/frontend.md „F3“
- docs/feature-parity.md FP-047, FP-048, FP-076, FP-149, NF-12, NF-13
- legacy/views/new-game.njk, legacy/public/js/new-game.js, legacy/public/js/attribute-skill-allocator.js
  (nur als Funktionsreferenz, nicht als Designvorlage)

UMFANG
Mehrstufiges Formular (Welt → Charakter → Verteilung → Zusammenfassung), Validierung/Grenzen nur vom Backend,
SSE-Fortschritt mit Abbruch, verständliche Fehlertexte, Profile speichern/laden.
Theme (F-05, docs/architecture.md §6.1): kleine additive Backend-Ergänzung WorldProfile.theme (Theme-ID,
nur Formatprüfung, Startprofile frontier-fantasy → fantasy, salvage-station → cyberpunk, Test, OpenAPI und
TS-Typen neu); im Formular Auswahl aus der Registry mit Live-Vorschau.

PHASENSPEZIFISCHE PRÜFUNGEN
- 422-Feldfehler werden den Feldern zugeordnet
- E2E: komplettes neues Spiel mit Fake-KI (Nachbau von legacy e2e new-game.smoke)
- Responsiv bei 375/768/1280 px (Screenshots)

ABSCHLUSS
Gemäß Loop-Protokoll §1.6 in docs/roadmap/prompts.md.

Arbeite nach dem Loop-Protokoll in docs/roadmap/prompts.md §1.
```

### F4 – Abenteuer-Ansicht

```text
PHASE: F4 – Abenteuer-Ansicht
SESSIONS: S19
COMMITS: nein

MISSION
Baue das Herzstück: lesen, handeln, Ergebnis verstehen. Immersiver Erzählverlauf, Eingabe, Live-Erzählung
per SSE, Wurfkarten, gruppierte Zustandsänderungen, Szenenpanel mit Ausgängen – mobil voll nutzbar.

LIES ZUSÄTZLICH
- docs/roadmap/frontend.md „F4“
- docs/architecture.md §9.3 (SSE-Protokoll), §7.6 (Zeitdarstellung)
- docs/vision.md §2, §7
- legacy/views/index.njk (Adventure-Tab) und legacy/public/js/chat.js, turn-state-diff-drawer.js
  (Funktionsreferenz)

UMFANG
FP-140, FP-026, FP-064 (Ausgänge als Aktionen), FP-020 (Sperren-Dialog), FP-156 (mobile Navigation).
Erzählcontainer mit lang=Kampagnensprache; Spielzeit aus {day_index, minute} formatiert.
Theme-Effekte (docs/architecture.md §6.1): Erzähltext erscheint mit der Text-Variante des aktiven Themes,
Wurfkarte mit dessen Würfel-Variante (dice-ink/dice-digital/dice-phone, neu in design/effects/).
Kampagnen-Theme: kleine additive Backend-Ergänzung ui_theme des Weltprofils (aus dem Kampagnen-Snapshot) in
einer Kampagnen-Antwort, mit Test, OpenAPI und TS-Typen neu; ThemeProvider mit worldTheme und campaignOverride
an die Kampagnenansicht anbinden.

PHASENSPEZIFISCHE PRÜFUNGEN
- Kein Wert wird clientseitig berechnet (Test: Wurfwerte unverändert aus der Antwort)
- SSE: Abbruch/Reconnect; Seiten-Reload während eines Zuges zeigt korrekten Endstand
- E2E: 3 Züge + Bewegung, auch bei 375 px; Eingabe + letzter Absatz ohne Scrollen sichtbar
- aria-live gedrosselt; prefers-reduced-motion respektiert (alle Theme-Effekte)
- E2E einmal je registriertem Theme

ABSCHLUSS
Gemäß Loop-Protokoll §1.6 in docs/roadmap/prompts.md.

Arbeite nach dem Loop-Protokoll in docs/roadmap/prompts.md §1.
```

### F5 – Charakter, Inventar, Quests

```text
PHASE: F5 – Charakterbogen, Inventar, Ausrüstung, Quests
SESSIONS: S20
COMMITS: nein

MISSION
Mach den eigenen Zustand verständlich und verwaltbar: Charakterbogen mit Lebensbalken, Bedürfnissen,
Status und Modifikator-Aufschlüsselung; Inventar mit Ausrüstungsslots; Quests und Questangebote.

LIES ZUSÄTZLICH
- docs/roadmap/frontend.md „F5“
- docs/feature-parity.md FP-033, FP-034, FP-042, FP-043, FP-090, FP-141, FP-143
- legacy/views/index.njk Modal playerAbilitySelectionModal (~2541, ~6040–6455) als Funktionsreferenz der Fähigkeitswahl

UMFANG
Wie Roadmap F5. Alle Aktionen ohne Drag-and-drop möglich (DnD nur optional).
Dazu FP-034 Fähigkeitswahl (Basis) gemäß Roadmap F5 Schritt 4, vorgezogen aus S37: fachlich vollständig
korrekt; den Ausbau (Liste in Roadmap F6) in S37 NICHT vorwegnehmen, aber in progress.md als offen führen.

PHASENSPEZIFISCHE PRÜFUNGEN
- Ausrüsten inkl. Fehlerfall (ungültiger Slot) getestet
- Questangebot annehmen/ablehnen; Angebot blockiert Züge wie im Backend
- E2E: gefundenes Item ausrüsten, Quest annehmen
- Fähigkeitswahl: Optionen erzeugen inkl. KI-Fehler, genau `required` wählen, 422 sichtbar, mehrere Stufen nacheinander
- E2E: Level-up (Spielleitermodus, set_level) → Fähigkeiten wählen → Zug wieder möglich

ABSCHLUSS
Gemäß Loop-Protokoll §1.6 in docs/roadmap/prompts.md.

Arbeite nach dem Loop-Protokoll in docs/roadmap/prompts.md §1.
```

### F6 – Oberflächen der großen Systeme und Lebendige Welt

```text
PHASE: F6 – Oberflächen der großen Systeme & Lebendige Welt
SESSIONS: S24, S26, S28, S31, S33, S37, S39, S42
COMMITS: nein
(Voraussetzung je Session: die zugehörige B6-Session ist abgeschlossen – siehe docs/progress.md.
 Empfehlung: auf 2–3 Sitzungen verteilen.)

MISSION
Mach jedes große System im Browser erlebbar: Zeit/Wetter, Kampf, Party/Fraktionen/NPCs, Crafting/Behälter/Handel,
Modul-Werkbank/Implantate/Zauber, Fähigkeitswahl/Präfixe/Aktionsvorschläge/Regeln-Seite, Karten mit
Listen-Alternative, Weltgeschehen der Lebendigen Welt.

LIES ZUSÄTZLICH
- docs/roadmap/frontend.md „F6“
- je Session: Features-Spalte in docs/roadmap/sessions.md und die Zeilen in docs/feature-parity.md
- Legacy-UI als Funktionsreferenz: legacy/views/index.njk (Modals), legacy/public/js/map.js, world-map.js,
  legacy/docs/mods/modules.md §UI

UMFANG
Gemäß sessions.md. Karten: Cytoscape plus gleichwertige Listenansicht für Tastatur/Screenreader.

PHASENSPEZIFISCHE PRÜFUNGEN
- Pro Dialog: alle Zustände + Backend-Validierungsfehler getestet
- E2E je Session für den Kernablauf (z. B. Kampfrunde, Crafting, Handel, Modul einbauen, Zauber wirken,
  Schnellreise, NPC-Neuigkeiten)
- axe ohne serious/critical; responsiv bei 3 Breiten

ABSCHLUSS
Gemäß Loop-Protokoll §1.6 in docs/roadmap/prompts.md (bei Teilbereich: für die genannten Sessions).

Arbeite nach dem Loop-Protokoll in docs/roadmap/prompts.md §1.
```

### F7 – Spielleitung, Story-Tools, Bilder

```text
PHASE: F7 – Spielleitung, Story-Tools, Bilder
SESSIONS: S47, S48
COMMITS: nein

MISSION
Schließe die UI-Parität: Story-Tools, Beziehungsgraph, Lorebooks, NPC-Bearbeitung, Slash-Befehle mit
Autovervollständigung, Spielleitermodus (deutlich gekennzeichnet), Bilder (Anzeige, Anfrage, Upload, Jobstatus,
gestaltete Platzhalter), Tooltips, Export, Statistikseite, optionaler Ton.

LIES ZUSÄTZLICH
- docs/roadmap/frontend.md „F7“
- docs/feature-parity.md §8, §9, §10

UMFANG
Gemäß sessions.md S47, S48.

PHASENSPEZIFISCHE PRÜFUNGEN
- Spielleitermodus-Funktionen ohne Modus ausgeblendet (Backend erzwingt zusätzlich 403)
- Upload-Fehlerfälle in der UI verständlich
- Beziehungsgraph mit Listen-Alternative; axe ohne serious/critical

ABSCHLUSS
Gemäß Loop-Protokoll §1.6 in docs/roadmap/prompts.md.

Arbeite nach dem Loop-Protokoll in docs/roadmap/prompts.md §1.
```

### F8 – Qualität und Paritätsabnahme Frontend

```text
PHASE: F8 – Qualität & Paritätsabnahme Frontend
SESSIONS: S50
COMMITS: nein

MISSION
Weise Qualität, Barrierefreiheit, Responsivität, vollständige deutsche Übersetzung und UI-Parität nach.
Keine neuen Features, außer den Überträgen in sessions.md S50 (Entscheidung des Nutzers, 2026-10-19).

LIES ZUSÄTZLICH
- docs/roadmap/frontend.md „F8“
- frontend/AGENTS.md §8–§11

UMFANG
axe auf allen Routen, Tastatur-Durchlauf, Screenshots 375/768/1280 px, Lighthouse lokal
(LCP Abenteuer-Ansicht < 2,5 s; Lighthouse ist als Dev-Abhängigkeit freigegeben), Bundle-Größe dokumentiert,
i18n vollständig, Abgleich aller UI-FP-Zeilen. Dazu die Überträge aus sessions.md S50 (awaiting_input als Code,
Kampagne umbenennen, Abbruch von …/move, Wurfkarten älterer Züge, Verlauf virtualisieren nach Messung), jeweils
mit Tests; Backend-Anteile additiv, mit Backend-Validierung. Papierkorb leeren entfällt.

PHASENSPEZIFISCHE PRÜFUNGEN
- Keine serious/critical axe-Funde
- de-Katalog vollständig (Schlüsselgleichheit grün); E2E mit UI=de/Kampagne=en und umgekehrt
- Keine MSW-/Mock-Importe in dist/
- Alle UI-FP: MIGRATED / DEFERRED / EXCLUDED mit Nachweis

ABSCHLUSS
Gemäß Loop-Protokoll §1.6 in docs/roadmap/prompts.md.

Arbeite nach dem Loop-Protokoll in docs/roadmap/prompts.md §1.
```

---

## 4. Integrationsphasen

### I1 – Docker-Basis (spielbar im Browser)

```text
PHASE: I1 – Docker-Basis
SESSIONS: S21
COMMITS: nein

MISSION
Mach das Spiel per `docker compose up` startbar und spielbar, mit persistentem Volume, Healthchecks,
SSE-fähigem nginx und dokumentiertem Backup/Restore.

LIES ZUSÄTZLICH
- docs/architecture.md §7.1 (host.docker.internal), §8.6, §12, §13
- docs/roadmap/backend.md „I – Integration und Auslieferung“
- README Abschnitt „Docker (geplant)“

UMFANG
compose.yaml, compose.dev.yaml, backend/Dockerfile (finalisiert), frontend/Dockerfile + nginx.conf
(proxy_buffering off für SSE), Volume ai_rpg_data, Healthchecks, non-root, read-only FS außer /data und /tmp,
extra_hosts für host.docker.internal, Port nur 127.0.0.1:8080. env_file .env nur für backend.

PHASENSPEZIFISCHE PRÜFUNGEN
- docker compose up -d --build → Health grün → im Browser neues Spiel + Züge (mit Fake-KI via E2E)
- docker compose restart → Kampagne noch vorhanden
- Ohne .env: UI zeigt „KI nicht konfiguriert“, kein Absturz
- Kein Secret im Image: docker history / Image-Inspektion + grep im Frontend-dist
- Backup- und Restore-Befehle aus der README einmal real ausgeführt
- README-Docker-Abschnitt von „geplant“ auf den tatsächlichen Stand aktualisiert

ABSCHLUSS
Gemäß Loop-Protokoll §1.6 in docs/roadmap/prompts.md.

Arbeite nach dem Loop-Protokoll in docs/roadmap/prompts.md §1.
```

### I2 – Finale Integration und Abnahme

```text
PHASE: I2 – Finale Integration & Abnahme
SESSIONS: S51
COMMITS: nein
FREIGABE EXTERNE KI: JA – ein vollständiger Smoke-Spielfluss gegen den in .env konfigurierten Provider.

MISSION
Weise nach, dass die gesamte Anwendung die Abnahmekriterien des Auftrags (§15) erfüllt.
Keine neuen Features.

LIES ZUSÄTZLICH
- README, docs/feature-parity.md, docs/progress.md komplett
- docs/roadmap/backend.md „I“, „B8“; docs/roadmap/frontend.md „F8“

UMFANG
Komplette E2E-Suite gegen Docker, Smoke mit echter KI (neues Spiel → 5 Züge → Bewegung → Speichern →
Neustart → Weiterspielen), Backup/Restore real, Abhaken jedes Abnahmekriteriums mit Nachweis.

PHASENSPEZIFISCHE PRÜFUNGEN
- Alle README-Befehle wortgetreu funktionsfähig
- E2E-Suite grün; Smoke mit echter KI grün oder Abweichungen dokumentiert
- README-Status „lauffähig (Docker)“ mit Datum und Testzahlen
- Checkliste Funktionalität / Backend / Frontend / KI / Persistenz & Sicherheit / Ausführung & Qualität
  vollständig mit Nachweisen in docs/progress.md

ABSCHLUSS
Gemäß Loop-Protokoll §1.6 in docs/roadmap/prompts.md.

Arbeite nach dem Loop-Protokoll in docs/roadmap/prompts.md §1.
```
