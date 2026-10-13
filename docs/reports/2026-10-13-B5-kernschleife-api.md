# Abschlussbericht B5 – Kernschleife und API v1 (S11–S14)

> Datum: 2026-10-13 · Phase: B5 · Sessions: S11, S12, S13, S14 (dazu Restarbeiten am 2026-10-13) · Status: **abgeschlossen** (offline und Smoke-Test gegen den echten Provider grün)
> Übergabe: [progress.md](../progress.md). Roadmap: [backend.md B5](../roadmap/backend.md). Architektur: [§5](../architecture.md#5-backend-modulstruktur), [§7.4](../architecture.md#74-zugablauf-vorschlag--validierung--anwendung), [§9](../architecture.md#9-api-verträge).

## 1. Ergebnis

Das Spiel ist über die HTTP-API spielbar:
- **neues Spiel** aus einem Weltprofil, mit validierter Spielfigur und KI-generierter Startregion, Start-Ort und Intro;
- **Züge** mit Deutung → Probe → Erzählung (SSE) → Extraktion → validierter, atomarer Anwendung;
- **Bewegung** über Ausgänge, wobei unerkundete Orte und Regionen genau einmal erzeugt werden;
- **Speichern, Laden, Snapshots** mit Autosave nach jedem Zug.

Offline ist alles mit dem Fake-Provider getestet. Gegen den echten Provider sind neues Spiel, Zug und Bewegung grün (Abschnitt 6). Mit dem Testmodell ist das aber sehr langsam.

## 2. Umgesetzt

| Bereich | Dateien | Inhalt |
|---|---|---|
| Commands (S11) | `domain/commands.py`, `domain/rules/campaign.py` | 28 Commands mit `apply`; `CampaignRules` als einzige Quelle aller Grenzen; `apply` kopiert jedes Command, damit Zustand und Zugprotokoll keine Objekte teilen |
| KI-Vorschläge (S11) | `ai/schemas/changes.py`, `ai/proposals.py` | 22 `ProposedChange`-Typen plus `time_passed` aus der Deutung; Referenz- und Grenzprüfung, Anwendung pro Vorschlag auf einer Kopie, Invariantenprüfung, Verwerfen mit Code und Grund |
| Generierung (S12) | `application/generation_service.py`, `ai/schemas/generation.py`, `domain/naming.py`, `domain/items/rarity.py` | Startplan, Stub-Expansion in einem Aufruf, Regionseingang → Region mit der Stub-ID, Intro; Namenssperren und Dedupe über den Inhalts-Check im Reparatur-Retry; Seltenheit per Seed-RNG; NPCs tragen generierte Ausrüstung |
| Startinhalte (S12) | `domain/content/`, `domain/new_game.py`, `tests/demo.py` | 2 Weltprofile, gregorianischer Kalender mit Legacy-Feiertagen, Charaktervorlagen; deterministische Demo-Kampagne |
| Kampagnen und Welt (S13) | `application/campaign_service.py`, `application/world_profiles.py`, `api/v1/{campaigns,world_profiles}.py` | neues Spiel, Liste, Umbenennen, Papierkorb, Snapshots, Szene, Orte, Regionen, Quests, Verlauf, Bewegung mit Begleitern, Ausgänge anlegen/löschen, Ausrüsten; Weltprofil-CRUD |
| Zug (S14) | `application/turn_service.py`, `api/v1/turns.py`, `ai/context.py` | Lock, Idempotenz, Hintergrundaufgabe, SSE mit Replay, Zugprotokoll, Autosave, Leichen-Countdown, Reisevorschlag |
| Regeln (Rest) | `domain/modifiers.py`, `domain/world/clock.py`, `rules/progression.py` | Modifikatoren aus Ausrüstung, Modulen, Implantaten und Ort; Tagesabschnitt, Datum, Feiertag, Licht; XP für besiegte Gegner einmal skaliert |
| Gateway (Rest) | `ai/gateway.py`, `core/settings.py`, `main.py` | Usage im Stream, `AI_MAX_TOKENS`, `AI_GENERATION_TIMEOUT_SECONDS`, Gateway erst beim ersten KI-Bedarf, keine `.env`-Ladung durch LiteLLM |
| Vertrag | `backend/openapi.json`, `tests/api/test_openapi.py` | OpenAPI vollständig beschrieben, Drift-Test |

Keine neuen Abhängigkeiten.

## 3. Nachweise der Akzeptanzkriterien

| Kriterium | Nachweis | Ergebnis |
|---|---|---|
| Pro `ProposedChange`-Typ: gültig, ungültige Referenz, Grenzverletzung, Typfehler | `tests/unit/ai/test_proposals.py` (Tabellen für alle 23 Typen, `test_every_change_type_has_all_four_cases`) | ✅ |
| Spielfluss: neues Spiel → 3 Züge (Probe, abgelehnt) → Bewegung zu Stub → speichern → neu laden → weiterspielen | `tests/integration/test_play.py::test_new_game_turns_move_reload_and_play_on` | ✅ |
| Doppelte `client_turn_id` → genau ein Zug | `test_the_same_client_turn_id_plays_only_once` | ✅ |
| Stream-Abbruch → Zug `failed`, Zustand unverändert | `test_a_broken_stream_fails_the_turn_and_changes_nothing` | ✅ |
| ≤ 3 KI-Aufrufe pro normalem Zug (Zugprotokoll) | `test_a_normal_turn_needs_at_most_three_ai_calls` | ✅ |
| REG-1 bis REG-6 | `tests/api/test_campaigns.py::test_reg1…`–`test_reg6…`, REG-3 zusätzlich `tests/api/test_turns.py::test_reg3_travel_prose_suggests_the_move_and_the_companion_comes_along` | ✅ |
| ALT-8, ALT-9 | `test_alt8_a_rejected_action_changes_nothing_but_the_record`, `test_alt9_an_impossible_checked_action_fails_without_its_mutation` | ✅ |
| NEED-1–6, NEED-8 (FP-039) | `tests/integration/test_needs.py` | ✅ |
| TIME-2 (FP-069) | `tests/unit/state/test_clock.py::test_time2_crossing_midnight_changes_day_date_weekday_and_lighting` | ✅ |
| Generierung deterministisch, Stub genau einmal, KI-Fehler lässt Stub | `tests/integration/test_generation.py` | ✅ |
| Demo-Kampagne deterministisch | `tests/integration/test_demo.py` | ✅ |
| OpenAPI vollständig, kein Drift | `tests/api/test_openapi.py` | ✅ |
| README „Spielen über die API“ per curl reproduzierbar | genau diese Befehle gegen einen Server mit Fake-KI ausgeführt (2026-10-12), alle Schritte liefen | ✅ |
| Docker-Image | `docker build` grün; im Container Health 200, zwei Weltprofile, neues Spiel ohne Provider → 503 `ai_unavailable` | ✅ |
| Ein kompletter Zug gegen den echten Provider (mit Freigabe) | `tests/smoke/test_external_play.py`, Lauf 4: 1 bestanden | ✅ (Abschnitt 6) |

## 4. Tests

- `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy app` (strict, 83 Dateien): grün.
- `uv run pytest -q`: **630 bestanden, 7 übersprungen.** Die 7 übersprungenen sind die externen Smoke-Tests (Grund: ohne `RUN_EXTERNAL_AI_TESTS=1`). Beginn B5: 443.

## 5. Wichtige Befunde und Abweichungen

Alle Abweichungen mit Begründung stehen in der Roadmap unter „Abweichungen (S11–S14)“. Die wichtigsten:

- **Bewegung nur über `/move`.** Ein Zug bewegt niemanden, er liefert ein erkanntes Reiseziel mit Begleitern als Vorschlag (wie Legacy REG-3).
- **Neues Spiel ist ein einziger Aufruf** `POST /campaigns`, gespeichert wird erst nach Erfolg.
- **Ein Aufruf pro Stub-Expansion** statt der Legacy-Kette aus drei bis vier Generatoren.
- **Tod nur als ausdrückliche Änderung** (`condition`). Den Tod des Spielers lehnt der Vorschlag ab; er kommt mit dem Kampf in B6.
- **Sicherheitsfund:** LiteLLM rief beim Import `load_dotenv()` auf und kopierte so die nächste `.env` aus einem Elternverzeichnis samt Keys in die Prozessumgebung. Behoben mit `LITELLM_MODE=PRODUCTION`, Regressionstest mit Gegenprobe.
- **Gleiche Objekte in Zustand und Command:** Ein Effekt aus `item_used` hätte beim Zeit-Tick die Wirkung des Gegenstands mitverändert, und das Zugprotokoll hätte spätere Änderungen mitgeschrieben. `apply` kopiert jetzt jedes Command, Regressionstest vorhanden.

## 6. Smoke-Test gegen den echten Provider

Mit Freigabe des Nutzers (2026-10-13) lief `tests/smoke/test_external_play.py` gegen `nvidia_nim/z-ai/glm-5.3-flash`, Sprache `de`.

**Lauf 1: rot.** Der Startplan kam zweimal leer zurück.
- Ein Diagnose-Aufruf zeigte die Ursache: 8 105 Ausgabe-Tokens, davon 6 139 Reasoning, und 227 s Laufzeit. Limit (4 000 Tokens) und Timeout (120 s) waren zu klein.
- Behoben mit `AI_MAX_TOKENS` (16 000) und `AI_GENERATION_TIMEOUT_SECONDS` (600).

**Läufe 2 und 3: rot.** Der Endpunkt beendete die Generierungsanfrage jeweils nach etwa 5 Minuten; nach 9 Versuchen kam 503. Zwei Ursachen, beide behoben:
- **Doppelte Wiederholungen:** Bei `nvidia_nim` entfernte LiteLLMs `drop_params` den Parameter `max_retries`. Der OpenAI-Client wiederholte deshalb jeden Router-Versuch zweimal selbst, das ergab 9 statt 3 Anfragen. Jetzt gelten `max_retries: 0` und `allowed_openai_params`; Test `test_only_the_router_retries` (openai und nvidia_nim, Verbindungsabbruch und 500).
- **Abbruch langer Anfragen:** Generierungsaufrufe laufen jetzt als Stream und werden am Ende ganz validiert (`TextRequest.stream`). Tests: `test_a_streamed_structured_call_is_validated_as_a_whole`, `test_generation_requests_are_streamed`.

**Lauf 4: grün** (1 bestanden, 39 min).

| Schritt | Dauer | Befund |
|---|---|---|
| Neues Spiel (Startplan, Start-Ort, Intro) | 1 550 s | Erster Startplan nach ~10 min leer: Reasoning hat vermutlich das Token-Limit aufgebraucht. Der Reparaturversuch war erfolgreich. Intro auf Deutsch. |
| Zug | 305 s | 3 Aufrufe ohne Reparatur: Deutung 30 s, Erzählung 244 s, Extraktion 30 s. Übernommen: `quest_received`, `time_passed`; nichts verworfen. Erzählung auf Deutsch. |
| Bewegung zu einem unerkundeten Ort | 492 s | Der Namens-Check (FP-089) wies „Bachwiese“ als doppelt zurück; Reparatur erfolgreich, Ziel „Schmiede Exterior“ mit einem NPC. |

**Bewertung:** Funktional ist die Kernschleife gegen ein echtes Modell bestätigt: strukturierte Ausgaben, Reparatur-Retries, Namensprüfung, Sprache, ≤ 3 Aufrufe pro Zug.

Mit diesem Reasoning-Modell ist das Spiel aber **nicht flüssig spielbar**: 26 min für ein neues Spiel, 5 min pro Zug. Dafür gibt es zwei Hebel; die Entscheidung liegt beim Nutzer.
- **Konfiguration (`.env`):** Reasoning beim Provider drosseln oder abschalten, oder ein schnelleres Modell eintragen.
- **Code:** den Startplan in kleinere Aufrufe teilen, dazu Fortschritt der Generierung per SSE (TI-14, B6).

## 7. Paritätsstatus

**→ MIGRATED in B5:**
- Zug: FP-001, FP-002, FP-012, FP-013, FP-016 (Backend).
- Neues Spiel und Intro: FP-027, FP-047.
- Charaktere: FP-030, FP-032, FP-039, FP-043.
- Welt: FP-060–064, FP-069, FP-076, FP-080, FP-089.
- Speichern und Weltprofile: FP-101, FP-104.
- Technik: TI-03, TI-04, TI-11, TI-15.
- Startinhalte: NF-13.

**Ergänzt:** FP-035 (XP für besiegte Gegner), FP-037 (Tod und Leichen im Zug), FP-100 (API).

**Basis, bleiben PLANNED:**
- FP-090: vollständig in B6.
- TI-07: TS-Typen in F0.
- NF-06: UI.
- NF-12: UI und Sprachlisten.

## 8. Überträge

- **Offen zur Entscheidung:** Tempo mit dem Testmodell (Abschnitt 6): Konfiguration oder kleinere Generierungsaufrufe.
- **B6:**
  - Tod des Spielers und Kampf;
  - NPCs aus `npc_appear` im Hintergrund nachgenerieren;
  - Fortschritt der Generierung per SSE (TI-14);
  - Quests vollständig;
  - Kampagnenregeln editierbar (FP-105, B7);
  - Sprachlisten pro Sprache;
  - Kalender und Tagesabschnitte konfigurierbar;
  - Weltprofil-Felder per KI ausfüllen.
- **B7:** `<N>` und `<f>` nur mit Spielleiterfreigabe (FP-005).
- **F0:** TS-Typen aus `backend/openapi.json`; E2E-Backend mit Fake-KI (Builder `tests/demo.py`).

## 9. Commit

`feat: B5 core loop and API v1 – validated AI proposals, world generation with start profiles, campaigns/new game/movement, turn pipeline with SSE and idempotency`
