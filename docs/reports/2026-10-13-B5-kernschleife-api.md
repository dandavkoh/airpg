# Abschlussbericht B5 – Kernschleife und API v1 (S11–S14)

> Datum: 2026-10-13 · Phase: B5 · Sessions: S11, S12, S13, S14 (dazu Restarbeiten am 2026-10-13) · Status: **offline abgeschlossen; Smoke-Test gegen den echten Provider offen**
> Übergabe: [progress.md](../progress.md). Roadmap: [backend.md B5](../roadmap/backend.md). Architektur: [§5](../architecture.md#5-backend-modulstruktur), [§7.4](../architecture.md#74-zugablauf-vorschlag--validierung--anwendung), [§9](../architecture.md#9-api-verträge).

## 1. Ergebnis

Das Spiel ist über die HTTP-API spielbar:
- **neues Spiel** aus einem Weltprofil, mit validierter Spielfigur und KI-generierter Startregion, Start-Ort und Intro;
- **Züge** mit Deutung → Probe → Erzählung (SSE) → Extraktion → validierter, atomarer Anwendung;
- **Bewegung** über Ausgänge, wobei unerkundete Orte und Regionen genau einmal erzeugt werden;
- **Speichern, Laden, Snapshots** mit Autosave nach jedem Zug.

Offline ist alles mit dem Fake-Provider getestet. Ein vollständiger Ablauf gegen den echten Provider ist **noch nicht** grün (Abschnitt 6).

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
| Ein kompletter Zug gegen den echten Provider (mit Freigabe) | `tests/smoke/test_external_play.py` | ❌ offen, Abschnitt 6 |

## 4. Tests

- `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy app` (strict, 83 Dateien): grün.
- `uv run pytest -q`: **624 bestanden, 7 übersprungen.** Die 7 übersprungenen sind die externen Smoke-Tests (Grund: ohne `RUN_EXTERNAL_AI_TESTS=1`). Beginn B5: 443.

## 5. Wichtige Befunde und Abweichungen

Alle Abweichungen mit Begründung stehen in der Roadmap unter „Abweichungen (S11–S14)“. Die wichtigsten:

- **Bewegung nur über `/move`.** Ein Zug bewegt niemanden, er liefert ein erkanntes Reiseziel mit Begleitern als Vorschlag (wie Legacy REG-3).
- **Neues Spiel ist ein einziger Aufruf** `POST /campaigns`, gespeichert wird erst nach Erfolg.
- **Ein Aufruf pro Stub-Expansion** statt der Legacy-Kette aus drei bis vier Generatoren.
- **Tod nur als ausdrückliche Änderung** (`condition`). Den Tod des Spielers lehnt der Vorschlag ab; er kommt mit dem Kampf in B6.
- **Sicherheitsfund:** LiteLLM rief beim Import `load_dotenv()` auf und kopierte so die nächste `.env` aus einem Elternverzeichnis samt Keys in die Prozessumgebung. Behoben mit `LITELLM_MODE=PRODUCTION`, Regressionstest mit Gegenprobe.
- **Gleiche Objekte in Zustand und Command:** Ein Effekt aus `item_used` hätte beim Zeit-Tick die Wirkung des Gegenstands mitverändert, und das Zugprotokoll hätte spätere Änderungen mitgeschrieben. `apply` kopiert jetzt jedes Command, Regressionstest vorhanden.

## 6. Offen: Smoke-Test gegen den echten Provider

Mit Freigabe des Nutzers (2026-10-13) lief `tests/smoke/test_external_play.py` gegen `nvidia_nim/z-ai/glm-5.3-flash`.

- **Lauf 1: rot.** Der Startplan des neuen Spiels kam zweimal leer zurück (`AIEmptyResponse`).
  - Ein Diagnose-Aufruf zeigte die Ursache: 8 105 Ausgabe-Tokens, davon 6 139 Reasoning, und 227 s Laufzeit.
  - Das Limit von 4 000 Tokens war also zu klein, das Timeout von 120 s ebenfalls.
  - Behoben mit `AI_MAX_TOKENS` (Standard 16 000) und `AI_GENERATION_TIMEOUT_SECONDS` (Standard 600).
- **Lauf 2: läuft noch, Ergebnis offen.** Zum Zeitpunkt des Berichts hatte der Client denselben Generierungsaufruf nach jeweils etwa 5 Minuten zweimal neu angesetzt (04:52 und 04:57 UTC). Das spricht für eine Grenze von rund 300 s beim Endpunkt oder im Client; geklärt ist das noch nicht.

**Nächster Schritt:** Ursache der 5-Minuten-Grenze klären. Danach den Startplan in kleinere Aufrufe teilen (Region, dann Gegenstände): Kleine Schemas verlangt AGENTS.md §10 ohnehin für langsame Modelle, und 4–5 Minuten pro Aufruf sind auch fürs Spielgefühl zu lang. Erst danach ist der Punkt „Mit Freigabe: ein kompletter Zug“ erfüllt.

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

- **B5-Rest:** Smoke-Test grün (Abschnitt 6).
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
