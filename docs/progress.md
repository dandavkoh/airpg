# Fortschritt

> Übergabeprotokoll zwischen den Sitzungen. Neueste Einträge stehen **oben**. Jede Session hängt am Ende genau einen Eintrag an (Format unten).
> Reihenfolge und Inhalt der Sessions: [roadmap/sessions.md](roadmap/sessions.md).

## Aktueller Stand

| | |
|---|---|
| Letzte abgeschlossene Session | **S14 + B5-Restarbeiten** (2026-10-13): **Phase B5 abgeschlossen**, Smoke-Test gegen den echten Provider grün |
| Nächste Session | **S15** – F0: Frontend-Gerüst (oder B6 nach Wahl des Nutzers). Vorher offen zur Entscheidung: Tempo mit dem Testmodell (Bericht B5 §6). |
| Tests | Backend: 630 bestanden, 7 übersprungen (externe Smoke-Tests ohne `RUN_EXTERNAL_AI_TESTS`); ruff, format, mypy (strict, 83 Dateien) grün; Docker-Image baut. Legacy: 2235 von 2290 grün (Referenzlauf 2026-10-11) |
| Offene Überträge | **Entscheidung:** Tempo mit `nvidia_nim/z-ai/glm-5.3-flash` (neues Spiel 26 min, Zug 5 min): Reasoning drosseln, anderes Modell oder Startplan in kleinere Aufrufe teilen. **B6:** Tod des Spielers und Kampf; NPCs aus `npc_appear` nachgenerieren; Fortschritt der Generierung per SSE (TI-14); Quests vollständig (FP-090); Sprachlisten pro Sprache (NF-12); Kalender und Tagesabschnitte konfigurierbar; Weltprofil-Felder per KI ausfüllen (FP-076); Handelsfelder (FP-084); Party-API; Module/Implantate/Zauber (FP-180–182); BUG-10. **B7:** `<N>`/`<f>` nur mit Spielleiterfreigabe (FP-005); `CampaignRules` editierbar (FP-105). **F0:** TS-Typen aus `backend/openapi.json` (TI-07); E2E-Backend mit Fake-KI (`tests/demo.py`). **Später:** Werkzeug zum Leeren des Papierkorbs. |

## Einträge

### 2026-10-13 – B5-Restarbeiten und Abschlussbericht

**Erledigt**
- Alle B5-Überträge aus früheren Sessions umgesetzt:
  - Modifikatoren aus Ausrüstung, Modulen, Implantaten und Ortseffekten in Proben, maximaler Gesundheit, Heilung und Zeit-Ticks (`domain/modifiers.py`);
  - neue Skills nur per Vorschlag (FP-032);
  - XP für besiegte Gegner einmal skaliert (BUG-03, FP-035).
- Neue Vorschläge:
  - `item_used`: Item-Wirkung, wird beim erneuten Benutzen aufgefrischt;
  - `condition`: Tod oder Kampfunfähigkeit, Leichen-Countdown pro Zug (FP-037).
- FP-069: Tagesabschnitt, Datum, Feiertag und Licht (`domain/world/clock.py`), TIME-2 nachgebaut; Uhr in Szene und Prompt.
- FP-039: Schwellen-Sätze der Bedürfnisse im Prompt, NEED-1–6 und NEED-8 nachgebaut.
- FP-043: NPCs tragen generierte Ausrüstung (automatisch angelegt); `POST …/player/equip|unequip`.
- REG-3 vollständig: Die Deutung erkennt Reiseziel und Begleiter, der Zug liefert `travel`, `/move` nimmt `companion_ids`.
- Gateway:
  - Usage im Stream (`stream_options.include_usage`);
  - `AI_MAX_TOKENS` (16 000) und `AI_GENERATION_TIMEOUT_SECONDS` (600);
  - LiteLLM lädt keine `.env` mehr (`LITELLM_MODE=PRODUCTION`).
- Fehler behoben: Zustand und Commands teilten Objekte; `apply` kopiert jetzt jedes Command.
- B5-Smoke `tests/smoke/test_external_play.py` mit Freigabe, 4 Läufe: Lauf 1 rot (Token-Limit), Läufe 2 und 3 rot (Abbruch nach 5 min, doppelte Retries), Lauf 4 **grün** nach den Fixes. Details im Bericht §6.
- Gateway-Fixes aus den Smoke-Läufen: nur noch Router-Retries (`max_retries: 0`, `allowed_openai_params`; vorher 9 statt 3 Anfragen bei `nvidia_nim`); Generierungsaufrufe gestreamt (`TextRequest.stream`).
- Abschlussbericht [reports/2026-10-13-B5-kernschleife-api.md](reports/2026-10-13-B5-kernschleife-api.md).

**Tests**
- Backend: `uv run pytest -q` → 630 bestanden, 7 übersprungen (externe Smoke-Tests, Grund: ohne `RUN_EXTERNAL_AI_TESTS`); ruff, format, mypy grün; Docker-Image baut, Container-Prüfung grün.
- Extern: `RUN_EXTERNAL_AI_TESTS=1 uv run pytest tests/smoke/test_external_play.py -m external_ai` → 1 bestanden (Lauf 4, 39 min: neues Spiel 1 550 s, Zug 305 s mit 3 Aufrufen, Bewegung 492 s).

**Paritätsstatus geändert:** FP-030, FP-032, FP-039, FP-043, FP-069 → MIGRATED; FP-035, FP-037, FP-064 Nachweise ergänzt.

**Abweichungen von der Planung:** Roadmap B5 „Abweichungen (S11–S14)“ ergänzt (Tod, XP, Item-Wirkung, Skills, Ausrüstung, Modifikatoren, Tagesabschnitte, FP-005 nach B7, `.env`-Fund, Token- und Zeitgrenzen).

**Offen / Übertrag:** siehe „Offene Überträge“.

**Commit:** `feat: B5 core loop and API v1 – validated AI proposals, world generation with start profiles, campaigns/new game/movement, turn pipeline with SSE and idempotency`

**Nächste Session:** S15 (F0) oder B6, nach Entscheidung zum Tempo

---

### 2026-10-12 – S14: Zug-Pipeline, SSE, Idempotenz (B5 – Phase abgeschlossen, Meilenstein)

**Erledigt**
- `application/turn_service.py`: Lock pro Kampagne (409), `client_turn_id` idempotent (anderer Text → 409), Zug als Hintergrundaufgabe. Ablauf: Deuten (`Intent`) → Probe mit Kampagnen-RNG → Erzählung gestreamt → `ChangeList` extrahieren → `apply_changes` → Verlauf → Autosave-Snapshot → atomares Speichern mit Versionsprüfung und `last_turn`.
- Zugprotokoll `turns/<id>.json`: Intent, Wurf, Grad, Erzählung, angewandte/verworfene Änderungen, Hinweise, KI-Aufrufe (Zweck, Provider, Modell, Latenz, Versuche), Fehler. Ein beim Neustart noch laufender Zug liest sich als `interrupted`.
- SSE `GET …/turns/{tid}/events` (`status`, `roll`, `narration_delta`, `turn_completed`/`turn_failed`, Heartbeat 15 s, Replay), Origin-Prüfung auch für den Stream. `AICancelled` beim Abbruch der Aufgabe.
- Gateway in der App verdrahtet (Konstruktion aus `Settings`, lazy; ungültig/leer → 503 `ai_unavailable`), `Budget.end_turn` nach jedem Zug.
- `ai/context.py` + `game_state.j2`: Prompt-Kontext aus `GameState` mit IDs; Extraktions-Prompt auf `ChangeList` umgestellt; Snapshots für alle neuen Templates.
- OpenAPI vollständig beschrieben, Export `backend/openapi.json` mit Drift-Test; README-Abschnitt „Spielen über die API“, mit genau diesen curl-Befehlen gegen einen Server mit Fake-KI geprüft.
- Demo-Kampagne `tests/demo.py` (NF-13).

**Tests**
- Backend: `uv run pytest` → 575 bestanden, 6 übersprungen (externe Smoke-Tests, Grund: ohne `RUN_EXTERNAL_AI_TESTS`); ruff, format, mypy grün.
- Akzeptanz: Spielfluss neues Spiel → 3 Züge (Probe, abgelehnt) → Bewegung zu Stub → Neuladen in frischer App → weiterer Zug `tests/integration/test_play.py::test_new_game_turns_move_reload_and_play_on`; ≤ 3 Aufrufe aus dem Zugprotokoll `test_a_normal_turn_needs_at_most_three_ai_calls`; doppelte `client_turn_id` `test_the_same_client_turn_id_plays_only_once`; Stream-Abbruch `test_a_broken_stream_fails_the_turn_and_changes_nothing`; ALT-8 `test_alt8_a_rejected_action_changes_nothing_but_the_record`; ALT-9 `test_alt9_an_impossible_checked_action_fails_without_its_mutation`; Budget `test_the_call_budget_per_turn_stops_a_turn_before_the_commit`; OpenAPI `tests/api/test_openapi.py`.

**Paritätsstatus geändert:** FP-001, FP-002, FP-012, FP-013, FP-016 (Backend), FP-101, TI-04, TI-11 → MIGRATED. FP-090 Basis (bleibt PLANNED), TI-07 Basis (TS-Typen in F0).

**Abweichungen von der Planung:** Roadmap B5 „Abweichungen (S11–S14)“, Architektur §5 und §9.2.

**Offen / Übertrag:** siehe „Offene Überträge“. Kein Zug gegen einen echten Provider (Freigabe nötig).

**Commit-Vorschlag:** ein Commit für Phase B5: `feat: B5 core loop and API v1 – commands and validated AI proposals, world generation with start profiles, campaigns/new game/movement, turn pipeline with SSE and idempotency`

**Nächste Session:** S15 (F0)

---

### 2026-10-12 – S13: Kampagnen-API, neues Spiel, Bewegung, Intro (B5, Teil 3)

**Erledigt**
- `application/campaign_service.py`: `POST /campaigns` = neues Spiel (Charakter validiert über die Punktepools, Kampagnensprache, Startregion, Start-Ort, Intro; gespeichert erst nach Erfolg), Liste, Abruf, Umbenennen, Löschen in den Papierkorb, Snapshots und Wiederherstellen, Szene, Orte, Regionen, Quests, Verlauf.
- Bewegung `POST …/move` über `exit_id`: nur Ausgänge des aktuellen Orts (sonst 422 ohne Mutation), Stub-Expansion, Begleiter reisen mit, Zeit + Reisezeit, `visited`, Verlaufseintrag `move` ohne Text.
- Ausgänge manuell anlegen/löschen (paarweise), neue Commands `VisitLocation`, `AddHistory`, `RemoveExit`.
- `RuleViolation` → 422 `invalid_action`; `Problem`-Modell und dokumentierte Fehlerantworten.

**Tests**
- `tests/api/test_campaigns.py` (25): neues Spiel, Intro, Sprache, Punktverteilung, KI-Fehler ohne Teilkampagne, CRUD, Snapshots, REG-1 bis REG-6, Lock, Ausgänge, Weltprofile.

**Paritätsstatus geändert:** FP-027, FP-047, FP-063, FP-064 → MIGRATED. NF-12 (Sprachfeld) und NF-06 (API): Basis, bleiben PLANNED wegen UI.

**Abweichungen:** neues Spiel ohne `/new-game` und `draft`; Bewegung nur per `/move` (REG-3/REG-4 entsprechend nachgebaut); Lock → 409. Details: Roadmap B5.

**Nächste Session:** S14

---

### 2026-10-12 – S12: Generierung und Startinhalte (B5, Teil 2)

**Erledigt**
- `application/generation_service.py`: neues Spiel (`NewGamePlan`), Stub-Expansion in einem Aufruf (`LocationDetails`), Regionseingang → Region mit der ID des Region-Stubs (`RegionPlan`), Intro. Alles-oder-nichts über `proposals.apply_all`; bei Fehlern bleibt der Stub.
- `ai/schemas/generation.py`; Übersetzung in Commands in `ai/proposals.py` (neue Commands `UpdateLocation`, `AddRegion`, `AddRegionStub`, `RemoveRegionStub`), Rückkanten beim Expandieren.
- FP-089: `domain/naming.py` (englische Sperrlisten, Dedupe) über den neuen Inhalts-Check `StructuredRequest.check` → Reparatur-Retry.
- FP-080: Seltenheit per Kampagnen-RNG (`domain/items/rarity.py`); NPC-Attributstufen wie Legacy.
- NF-13: `domain/content/` mit zwei Weltprofilen (`frontier-fantasy`, `salvage-station`), gregorianischem Kalender und Charaktervorlage; FP-104: `SettingsRepository` und `/world-profiles`-CRUD.
- `domain/new_game.py`: Charaktererstellung und Zustandsgerüst.

**Tests**
- `tests/integration/test_generation.py` (10): deterministisch pro Seed, genau einmal expandiert, KI-Fehler lässt Stub, Regionseingang, Namen repariert, unbekanntes Ausgangsziel repariert.

**Paritätsstatus geändert:** FP-060, FP-061, FP-062, FP-076, FP-080, FP-089, FP-104, NF-13 → MIGRATED (Nachweise teils erst mit S13/S14 vollständig).

**Abweichungen:** ein Aufruf pro Stub-Expansion; `legacy/new-game-settings/` ist gitignored (F-03), nur Struktur übernommen; zwei statt drei Profile.

**Nächste Session:** S13

---

### 2026-10-12 – S11: Commands, ProposedChange, CampaignRules (B5, Teil 1)

**Erledigt**
- `domain/commands.py`: Command-Union für die P0-Änderungen mit `apply`; `domain/rules/campaign.py` `CampaignRules` (Grenzen für Zeit, Reisezeit, Statusdauer, Währung, Mengen, neue Entitäten pro Zug; XP und Umstände aus Charakter- und Probenregeln).
- `ai/schemas/changes.py`: 18 `ProposedChange`-Typen (Referenzen per ID, Mengen als Stufen) plus `TimePassed` aus der Deutung.
- `ai/proposals.py`: Referenz- und Grenzprüfung, Übersetzung, Anwendung pro Vorschlag auf einer Kopie, Invariantenprüfung, verworfene Vorschläge mit Code und Grund. Schadens- und Heilmengen wie Legacy (`_severityToDamage`, `_estimateHealingAmount`, JS-Rundung).

**Tests**
- `tests/unit/ai/test_proposals.py` (72): je Typ gültig, ungültige Referenz, Grenzverletzung, Typfehler/lokalisierte Werte; atomares Verwerfen; Entitätsgrenze; Stapelteilung.

**Paritätsstatus geändert:** TI-03, TI-15 → MIGRATED.

**Nächste Session:** S12

---

### 2026-10-12 – S10: Externer KI-Smoke-Test (B4 – Phase abgeschlossen)

**Erledigt**
- `backend/tests/smoke/test_external_ai.py` (Marker `external_ai`): Text, strukturiert ohne (10×) und mit (5×) `response_format`, Streaming, Kontext 8k/16k/32k mit Code-Wort (Abbruch beim ersten Fehler), ein Zug mit Sprache `de` (`Intent` über die echten Prompts, Minuten 9:00→12:00, danach deutsche Erzählung). Skip ohne `RUN_EXTERNAL_AI_TESTS=1` in der Prozessumgebung (nicht aus `.env`) oder ohne Provider; getestet wird der erste Eintrag in `AI_PROVIDERS`.
- OpenRouter `google/gemma-4-31b-it:free`: 17:00–17:29 UTC durchgehend 429 „rate-limited upstream“ (ca. 18 Anfragen, keine Tokens) → Stopp mit Empfehlung.
- Nutzerentscheidung: NVIDIA-Endpunkt. `.env` umgestellt (Sicherung `.env.bak-openrouter-2026-10-12`, gitignoriert): `nvidia-glm` (`nvidia_nim/z-ai/glm-5.3-flash`) zuerst, `nvidia-kimi` (`nvidia_nim/moonshotai/kimi-k3`) als Fallback. Kimi: 363 s für einen Einzeiler, zweite Probe rot → nicht weiter gemessen.
- GLM-Lauf: 6/6 grün, 25 Aufrufe, JSON-Treue 15/15 im ersten Versuch, Kontext bis 30k Tokens, deutsche Erzählung mit kanonischen Feldern; Latenz 22–78 s.
- `docs/ai-provider-notes.md` (ohne Secrets); A-04 bestätigt, §7.7, Roadmap B4 (Status, Abweichungen), README, FP-110-Notiz aktualisiert.
- Worktree: `.env` als Symlink auf die `.env` des Hauptcheckouts (gitignoriert).

**Tests**
- Extern: `RUN_EXTERNAL_AI_TESTS=1 uv run pytest -m external_ai` → 6 bestanden, 443 abgewählt (874 s).
- Offline: siehe Abschlussvalidierung im Bericht; Smoke-Tests dort übersprungen mit Grund.

**Paritätsstatus geändert:** keiner (FP-110 nur Notiz ergänzt).

**Abweichungen von der Planung:** Testmodell gewechselt (Nutzerentscheidung); `max_tokens` großzügig wegen Reasoning-Modell. Siehe Roadmap B4 „Abweichungen (S10)“.

**Offen / Übertrag (B5):** Usage im Stream fehlt (`stream_options.include_usage`); `max_tokens` großzügig; Latenz 1,5–2,5 min pro Zug (Streaming, Fortschritt, Timeouts); LiteLLM meldet keine Kosten für das Modell.

**Commit-Vorschlag:** `test(ai): B4 external smoke tests (opt-in) and provider notes – GLM-5.3-flash via NVIDIA confirmed`

Bericht: [reports/2026-10-12-B4-ki-smoke-test.md](reports/2026-10-12-B4-ki-smoke-test.md).

**Nächste Session:** S11 (B5)

---

### 2026-10-12 – S09: Strukturierte Ausgaben, Budget, Prompts (B3, Teil 2 – Phase abgeschlossen)

**Erledigt**
- `run_structured` (gemeinsam für `LiteLLMGateway` und `FakeGateway`): Schema im System-Prompt, `response_format` nur bei bestätigter Unterstützung, toleranter JSON-Extraktor (Prosa, Code-Fences), strikte Validierung, ein Reparatur-Retry mit Fehlerliste (Feldpfade, nie die Eingabe), danach `AIInvalidOutput` bzw. `AIEmptyResponse`.
- `app/ai/budget.py`: Aufrufe pro Zug (inkl. Reparatur-Retries), Hintergrund-Lane abschaltbar und nur ohne laufenden Vordergrundaufruf; `AIBudgetExceeded` (429 `budget_exceeded`).
- Aufrufprotokoll `ai_call` (Zweck, Zug, Provider, Modell, Tokens, Kosten, Latenz, Versuche, Ergebnis), Volltext nur mit Debug-Verzeichnis (JSONL pro UTC-Tag, redigiert).
- Fähigkeitsprüfung einmal pro Provider beim ersten Aufruf im Thread; nicht unterstützte `extra`-Optionen werden protokolliert (FP-119). Befund: Für `ollama/…` fragt LiteLLM dabei den Modellserver; im Konstruktor hätte das die Suite ins Netz geführt – die Netzwerksperre aus S08 hat es erkannt.
- Prompts `app/ai/prompts/`: `system.j2`, `base_context.j2`, `tasks/intent.j2`, `tasks/narration.j2`, `tasks/extract_changes.j2` (aus `base-context.xml.njk`, `plausibility-check.njk`, `player-action.njk`, `events-xml.njk`), Sprachanweisung per BCP-47; Snapshot-Tests.
- Erstes KI-Schema `app/ai/schemas/intent.py` (`Intent`, `SkillCheck`, `OpposedCheck`, `CircumstanceModifier`) mit Domänen-`Difficulty` und `Minutes`.

**Tests**
- Backend: ruff, format, mypy (strict, 62 Dateien) grün; `uv run pytest -q` → 443 bestanden, 0 übersprungen.
- Akzeptanzkriterien B3 mit Nachweis: Timeout `test_timeout_is_retried_then_raises_ai_timeout`; 429 `test_rate_limit_carries_retry_after`; 5xx `test_server_error_is_retried_a_bounded_number_of_times`; Verbindung `test_connection_error_raises_ai_unavailable`; Modell `test_unknown_model_raises_model_not_found`; leer `test_empty_answer_raises_empty_response` und `[empty]`; kein JSON `[no-json]`; Schemafehler `[schema-error]` (`test_after_the_repair_attempt_a_controlled_error_is_raised`); Stream-Abbruch `test_stream_abort_raises_ai_unavailable`; Fallback `test_fallback_to_second_provider`; Budget `test_calls_per_turn_are_capped_and_reset_per_turn`, `test_gateway_enforces_the_budget_before_calling`; Kanarien-Key `test_canary_key_is_not_in_errors_or_logs`, `test_ai_health_lists_names_models_and_routes_but_no_secrets`; selbstgehostet `test_self_hosted_providers_without_key_are_parsed`; Sprachneutralität `test_intent_rejects_localized_values`, `test_date_text_is_rejected_through_the_repair_path`; Prompt-Snapshots `test_prompt_matches_snapshot`; kein Netz `test_the_suite_notices_network_access_even_when_it_is_swallowed`.

**Paritätsstatus geändert:** FP-112, FP-113, FP-115, FP-116, FP-117, FP-119, FP-125, TI-09, TI-10 → MIGRATED. TI-15: weitere Basis, bleibt PLANNED (Test pro `ProposedChange`-Schema in S11). TI-05 bleibt PLANNED (UI, Spielstände).

**Abweichungen von der Planung:** Roadmap B3 „Abweichungen (S09)“, Architektur §7.5 und §7.7 (gemeinsame `run_structured`, Fähigkeitsprüfung beim ersten Aufruf, Budget zählt Reparatur-Retries, `game_state` vorgerendert bis B5, erstes Schema `Intent`, kein Recorder).

**Offen / Übertrag:** siehe „Offene Überträge“ oben (B4, B5). Nachträglich geprüft: `docker build` mit litellm/jinja2 grün, im Container `/api/v1/health` und `/api/v1/ai/health` → 200. Bericht: [reports/2026-10-12-B3-ki-gateway.md](reports/2026-10-12-B3-ki-gateway.md). Hinweis für B4: Der Worktree hat keine `.env`; die Smoke-Tests brauchen die `.env` des Hauptcheckouts.

**Commit-Vorschlag:** ein Commit für Phase B3: `feat(ai): B3 AI gateway – LiteLLM providers and routes, error hierarchy, fallback, budget, structured output with repair retry, Jinja2 prompts, fake gateway, /ai/health`

**Nächste Session:** S10 (B4, eigene Freigabe nötig)

---

### 2026-10-12 – S08: KI-Gateway (B3, Teil 1)

**Erledigt**
- Abhängigkeiten `litellm==1.105.0` und `jinja2==3.1.6` (exakt gepinnt, Architektur §4).
- `app/ai/providers.py`: eindeutige Namen, `AI_ROUTES` gegen die Provider geprüft, `fallback_chain` (gerouteter Provider zuerst, `null` deaktiviert), neue Felder `system_prompt_append`/`prefill`.
- `app/ai/gateway.py`: `TextRequest`/`TextResult`/`TextDelta`, `AIError`-Hierarchie (als `AppError`), `AIGateway`-Protokoll, `LiteLLMGateway` mit `complete_text` und `stream_text` (Router-Retries, eigener Fallback, Semaphor pro Provider, Timeout zwischen Chunks, Usage und Kosten, Prefill).
- `app/ai/fake.py`: `FakeGateway` mit Skript pro Zweck, Skriptdatei und `assert_consumed`.
- `GET /api/v1/ai/health` (`app/api/v1/ai.py`, `application/health.ai_health`): Namen, Modelle, Routen, Feldpfade; keine Keys, kein `api_base`, kein Aufruf.
- Sicherheitsfunde behoben: LiteLLM schrieb eigene Klartext-Logs an der Redaktion vorbei (jetzt über den JSON-Handler, ab WARNING); LiteLLM las ohne Key Provider-Keys aus `os.environ` (jetzt Platzhalter `"none"`); `supports_response_schema` für `ollama/…` öffnet eine Netzverbindung (wird in S09 berücksichtigt).
- `tests/conftest.py`: Netzwerksperre blockiert auch DNS und lässt den Test beim Teardown scheitern, wenn ein Versuch stattfand (Gegenprobe `test_the_suite_notices_network_access_even_when_it_is_swallowed`).

**Tests**
- Backend: ruff, format, mypy (strict, 58 Dateien) grün; `uv run pytest -q` → 402 bestanden, 0 übersprungen.
- Fehlerpfade gegen gemockten HTTP-Transport (echter LiteLLM-Code): Timeout, 429 mit `Retry-After`, 5xx mit begrenzter Versuchszahl, Verbindungsfehler, Modell nicht gefunden, leere Antwort, Stream-Abbruch, Stream-Stillstand, Fallback (Text und Stream), Kanarien-Key.

**Paritätsstatus geändert:** FP-110, FP-111, FP-114 → MIGRATED. FP-112, FP-113, FP-117, FP-119, TI-05: Basis, bleiben PLANNED.

**Abweichungen von der Planung:** siehe Roadmap B3 „Abweichungen (S08)“ und Architektur §7.1–§7.3 (eigener Fallback statt Router-Fallbacks, Cooldowns aus, zusätzliche Provider-Felder, `AIError` als `AppError`, `AICancelled` erst in B5, Gateway noch nicht in der App verdrahtet).

**Offen / Übertrag:** B5: Gateway in der App verdrahten (`AI_PROVIDERS` ungültig → 503 `ai_unavailable`), `AICancelled` beim SSE-Abbruch.

**Commit-Vorschlag:** ein Commit für Phase B3 nach S09.

**Nächste Session:** S09

---

### 2026-10-12 – S07: Legacy-Testkorpus (B2, Teil 3 – Phase abgeschlossen)

**Erledigt**
- `backend/tests/legacy_fixtures/loader.py`: liest die Formate 1.0–1.2 nur lesend und bildet sie auf `GameState` ab. Jedes Legacy-Feld ist abgebildet oder ausdrücklich verworfen; unbekannte Felder sind Lücken und lassen den Test scheitern. Die Ausgabe geht strikt durch `GameState.model_validate_json`.
- `test_legacy_corpus.py`: 28/28 laden, Zahlen = `metadata.json`, Store-Roundtrip pro Spielstand, Hash-Vergleich der Quelldateien, Skalierung der Bedürfniswerte im 1.0-Format.
- Modell-Lücken geschlossen (`docs/data-model.md` §6): Eingangs-Stubs dürfen zu einem `RegionStub` gehören (G-01, Invariante angepasst); Diagnosefelder im Verlauf begründet verworfen (G-02); Format 1.0 → 1.1 (G-03).
- Dokumentierte Reparaturen mit Zählern: 1438 Platzhalter-Effekte, 21 ungültige Modul-Slots, 15 verwaiste Stub-Herkünfte, 1 nachregistrierter Skill, 2 nicht-numerische Item-Werte.
- Gemessen: größter `state.json` 1,4 MB, Speichern ca. 33 ms, Laden ca. 36 ms.

**Tests**
- Backend: ruff, format, mypy (strict, 55 Dateien) grün; `uv run pytest -q` → 375 bestanden, 0 übersprungen (59 davon Korpus, ca. 8 s).

**Paritätsstatus geändert:** TI-12 → MIGRATED (`tests/legacy_fixtures/test_legacy_corpus.py`). FP-102 → MIGRATED (mit S06).

**Abweichungen von der Planung:** Loader unter `tests/` statt `app/persistence/` (Roadmap B2, Architektur §5).

**Offen / Übertrag:** siehe „Offene Überträge“ oben.

**Commit-Vorschlag:** ein Commit für Phase B2: `feat(backend): B2 game state model, atomic campaign store with snapshots and migrations, legacy save corpus`

**Nächste Session:** S08

---

### 2026-10-12 – S06: Persistenz (B2, Teil 2)

**Erledigt**
- `app/persistence/json_store.py`: `atomic_write` (Temp-Datei → fsync → `os.replace` → fsync des Verzeichnisses), `safe_path`/`check_id` (nur ASCII-IDs, `is_relative_to` nach `resolve`), `move`.
- `app/persistence/repository.py`: Protokoll `CampaignRepository` und `JsonCampaignRepository` mit `list_campaigns` (nach „zuletzt gespielt“), `create`, `load`, `save` (optimistische Sperre `expected_version`), `snapshot` (Rotation in den Papierkorb), `list_snapshots`, `restore` (vorher Snapshot `pre-restore`), `delete` (in den Papierkorb). Fehler `not_found`, `conflict`, `campaign_corrupt` (500), `validation_error`.
- Strenges Lesen und Schreiben: Jeder Zustand wird vor dem Speichern strikt zurückgelesen, inklusive Invarianten.
- `app/persistence/migrations.py`: lineare Kette `MIGRATIONS[n]: n → n+1`, beim Laden Snapshot `pre-migration` und atomares Zurückschreiben.
- `tests/conftest.py`: Session-Prüfung, dass kein Test eine Datei im Repository anlegt oder ändert (Gegenprobe mit einem schreibenden Test: schlägt an).

**Tests**
- Backend: ruff, format, mypy grün; `uv run pytest -q` → 316 bestanden, 0 übersprungen.
- Abbruch-Simulation (`os.replace` bzw. `os.fsync` wirft): alter Stand intakt, keine Temp-Datei (`test_a_crash_before_replace_leaves_the_old_file_intact`).
- Pfadangriffe (`../`, absolut, Backslash, Unicode-Lookalikes, Vollbreiten-Ziffern, Zeilenumbruch, NUL, Symlink aus dem Datenverzeichnis) abgewiesen.

**Paritätsstatus geändert:** FP-100 → MIGRATED (Persistenz; API in B5). TI-02 → MIGRATED. FP-101, TI-11, NF-06: Basis, bleiben PLANNED.

**Abweichungen von der Planung** (Roadmap B2, Architektur §8): `list_campaigns` statt `list`, `create` zusätzlich; Snapshot-IDs mit Bindestrich; rotierte Snapshots in den Papierkorb; `campaign_corrupt` = 500; Lock pro Kampagne erst in B5.

**Nächste Session:** S07

---

### 2026-10-12 – S05: Weltmodell und `GameState` (B2, Teil 1)

**Erledigt**
- Eingangsprüfung: 242 Tests grün, ruff/format/mypy grün.
- Analyse aller 28 Legacy-Spielstände (Feldstruktur, Zahlen, Inkonsistenzen) als Grundlage.
- `app/domain/fields.py` (Name, Text, LongText, Language, …), `world/time.py` (`GameTime{day_index, minute}`), `world/calendar.py` (Indizes statt Namen), `world/location.py`, `world/exits.py`, `world/region.py` (inkl. `RegionStub`, Wetter, Blueprints), `world/profile.py` (Weltprofil mit Sprache und Modul-Slottypen), `world/scheduled_events.py`, `items/thing.py` (ohne Stapelmenge; Module, Implantat-Slot, Behälter), `story/{quests,factions,trackers,mysteries,history}.py`, `characters/spells.py`; `Actor` um alle persistierten Felder aus §15 A.1 erweitert (inkl. `implants`, `spells`).
- `app/domain/state.py`: `GameState` mit `invariant_violations` (Verweise, genau ein Halter pro Ding, Ausrüstung, Implantate, Module, Regionen, Ausgänge, Zyklen).
- `docs/data-model.md`: Modell, Invarianten, alle Abweichungen vom Legacy-Modell.
- Befund TI-15: Pydantic liest im laxen Modus `"1.000"` als 1. Deshalb wird gespeicherter Zustand immer strikt gelesen.

**Tests**
- Backend: ruff, format, mypy grün; `uv run pytest -q` → 279 bestanden, 0 übersprungen.

**Paritätsstatus geändert:** keiner auf MIGRATED. Datenmodell-Basis in der Migrationsspalte vermerkt für FP-060–063, FP-069, FP-070, FP-080, FP-090, FP-092, FP-180–182, TI-15.

**Abweichungen von der Planung:** `domain/commands.py` entfällt bis B5 (keine ungenutzte Abstraktion).

**Nächste Session:** S06

---

### 2026-10-11 – Nachtrag zu B1: Provider-Key direkt in `AI_PROVIDERS`

**Erledigt** (Auftrag des Nutzers: keine Extra-Variablen, keine Sonderregeln für Provider)
- `ProviderConfig`: `api_key_env` entfernt; der Key steht optional im Eintrag (`api_key`, `SecretStr`). Ein altes `api_key_env` ist jetzt ein Konfigurationsfehler (`misconfigured`).
- Log-Redaktion: `register_secret`; `create_app` registriert jeden `api_key` aus `AI_PROVIDERS` (`secret_keys`, auch bei ungültiger Liste). Damit ist der Übertrag aus S01 erledigt (Keys aus `.env` standen nicht in `os.environ`).
- `.env.example`, README, `AGENTS.md`, `backend/AGENTS.md`, Architektur §7.1/§7.7/§14, Roadmap B0/B4, `prompts.md` angepasst.
- Lokale `.env` im Hauptcheckout umgestellt (Key aus der alten Variable in den Provider-Eintrag übernommen, alte Variable entfernt; Werte wurden nicht ausgegeben). Sicherung: `.env.bak` (gitignored, Rechte 600).

**Tests**
- Backend: ruff, format, mypy grün; `uv run pytest -q` → 242 bestanden. Neuer Kanarien-Fall mit einem Key ohne `sk-`-Präfix, der nur durch die Registrierung maskiert wird; Gegenprobe: ohne Registrierung wird der Test rot.

**Nächste Session:** S05

---

### 2026-10-11 – S04: Statuseffekte, Bedürfnisse, Tod, Inventar, Ausrüstung, Kampf (B1, Teil 3 – Phase abgeschlossen)

**Erledigt**
- `characters/status_effects.py`: `StatusEffect` mit Modifikatoren, Bedürfnis-Deltas pro Minute und Restdauer; Effekte wirken automatisch auf alle effektiven Werte.
- `characters/actor.py`: Lebenszustand (`kill`, `incapacitate`, `revive`, `finalize_turn`), `add_status_effect`/`remove_status_effect`, `preserve_health_ratio`, Felder für Effekte, Bedürfnisse, Inventar, Ausrüstung, Währung.
- `characters/needs.py`: datengetriebene Leisten, Zielgruppen, Stufenänderungen, Schwellen, Ticks.
- `characters/ticks.py`: `advance_time` in Legacy-Reihenfolge.
- `characters/inventory.py`: atomares Übertragen, Teilen, Zusammenführen, Währung.
- `characters/gear.py`: 17 Slots aus YAML, `equip`/`unequip` mit typisierten Fehlern.
- `rules/combat.py`: Treffer- und Schadensformeln; `checks.py` teilt dafür `bounded_circumstance` und `roll_d20`.
- `docs/rules.md` §10–14; Bericht `docs/reports/2026-10-11-S04-effekte-beduerfnisse-inventar-kampf.md`.

**Tests**
- Backend: ruff, format, mypy (strict, 32 Dateien; zusätzlich `mypy --strict app/domain`) grün; `uv run pytest -q --cov=app/domain/rules --cov=app/domain/characters --cov-fail-under=90` → 236 bestanden, 0 übersprungen, Abdeckung 99,5 %.
- Property-Tests: Inventarmengen bleiben über 2000 Zufallsoperationen erhalten, fehlgeschlagene Operationen ändern nichts; Zeit läuft monoton (Regeneration, `advance_time`).

**Paritätsstatus geändert:** FP-037, FP-038 → MIGRATED. FP-039, FP-042, FP-043, FP-095: Basis, bleiben PLANNED. BUG-11 auf Domänenebene behoben. TI-08: BUG-01–07 erledigt.

**Abweichungen von der Planung** (dokumentiert in `roadmap/backend.md` B1 und `docs/rules.md`): Tod und Kampfunfähigkeit als Flags; Inventar als ID → Menge; Währung lehnt Überziehen ab; unbekannte Wirksamkeit ist ein Fehler.

**Offen / Übertrag:** siehe „Offene Überträge“ oben.

**Commit:** ein Commit für Phase B1 (Amend), Nachricht: `feat(domain): B1 rules core – dice, formulas, checks, actors, effects, needs, inventory, combat`

**Nächste Session:** S05

---

### 2026-10-11 – S03: Akteur, Attribute, Skills, Punktepools, Gesundheit, XP (B1, Teil 2)

**Erledigt**
- `app/domain/defs/`: alle 15 `legacy/defs/*.yaml` kopiert (Herkunftszeile im Kopf, Inhalt unverändert), Loader `defs.load()`.
- `app/domain/ids.py`: `Id`-Typ (`^[a-z0-9][a-z0-9-]{0,63}$`), `slugify`.
- `app/domain/characters/attributes.py`: Attributdefinitionen aus YAML, `Modifier` mit den vier Legacy-Quellen.
- `app/domain/characters/skills.py`: `SkillRegistry` (21 Default-Skills, Suche ohne Groß-/Kleinschreibung, keine Auto-Registrierung).
- `app/domain/characters/actor.py`: `CharacterRules`, `Actor`-Kernmodell, effektive Werte, eine Bonusformel, `check_side` (Brücke zu den Proben), Gesundheit (Maximum, Schaden/Heilung, Regeneration, Abgleich bei Maximum-Änderung, `set_level`), Punktepools und geprüfte Schreibwege.
- `app/domain/rules/progression.py`: XP mit Deckel und einfacher Skalierung, Überlauf, Level-up mit Vollheilung, Party-Verteilung, Levelmaximum.
- `docs/rules.md` §6–9; README-Entscheidung E-04a (Bonusformel, vom Nutzer bestätigt).

**Tests**
- Backend: ruff, format, mypy (strict, 26 Dateien) grün; `uv run pytest -q` → 177 bestanden, 0 übersprungen. Abdeckung `rules` + `characters` 99 %.
- Property-Test: Regeneration ist monoton, bleibt ≤ Maximum und hängt nicht von der Aufteilung der Zeit ab.

**Paritätsstatus geändert:** FP-031, FP-033, FP-035, FP-036 → MIGRATED. FP-030 und FP-032: Basis, bleiben PLANNED (Gründe in der Paritätstabelle). BUG-02, BUG-03, BUG-06, BUG-07 behoben (Regressionstests).

**Abweichungen von der Planung** (dokumentiert in `roadmap/backend.md` B1 und `docs/rules.md`): `Actor` nur mit Regelfeldern; externe Modifikatoren als Liste; `Id` in `domain/ids.py`; Party-XP mit Originalbetrag pro Empfänger.

**Offen / Übertrag:** siehe „Offene Überträge“ oben.

**Commit-Vorschlag:** ein Commit für die Phase B1 (Amend), Nachricht siehe Phasenende.

**Nächste Session:** S04

---

### 2026-10-11 – S02: Würfel, Formeln, Proben (B1, Teil 1)

**Erledigt**
- Branch auf den S01-Commit `c9df836` vorgespult (fast-forward; der Worktree stand noch auf `58dbcf5`).
- `app/domain/rules/dice.py`: `Rng` (SplitMix64, Zustand = eine Ganzzahl, JSON-serialisierbar), `roll()` für `[N]dS[kh|kl|dh|dl K][±M]`.
- `app/domain/rules/formulas.py`: Formelauswertung über `ast`-Whitelist (kein `eval`), Funktionen und Variablen wie `formula-evaluator.js`.
- `app/domain/rules/checks.py`: `CheckRules` (DC, Margins, kritische Schwellen; Validierung für Level 1–20), `resolve_check`, `resolve_opposed_check`, `classify`, `parse_difficulty`, `automatic_degree`.
- `app/domain/errors.py`: `RuleViolation(code, message)`.
- `docs/rules.md` angelegt (§1–5); Bericht `docs/reports/2026-10-11-S02-wuerfel-formeln-proben.md`.
- README, Roadmap B1 und Architektur §4 nachgezogen.
- Abhängigkeiten: `pyyaml` (laut Architektur), dev `pytest-cov` (für die Abdeckungsprüfung der Phase) und `types-pyyaml` (mypy strict).

**Tests**
- Backend: ruff, format, mypy (strict, 19 Dateien) grün; `uv run pytest -q` → 123 bestanden, 0 übersprungen. Abdeckung `app/domain/rules` 99 %.

**Paritätsstatus geändert:** FP-003, FP-004 → MIGRATED. BUG-01, BUG-04, BUG-05 behoben (Regressionstests). TI-04 Basis.

**Abweichungen von der Planung:** keine Architekturabweichung. Statt `hypothesis` werden Property-Tests mit dem eigenen Seed-RNG geschrieben (keine zusätzliche Abhängigkeit). DC wird aufgerundet (gleichwertig zur Legacy-Logik, `docs/rules.md` §4.1).

**Offen / Übertrag:** B5: Wurfprotokoll im Zug (TI-04), Prüfung „Gegner ≠ Handelnder“ bei der Akteursauflösung, GM-Freigabe für `<N>` (FP-005).

**Commit-Vorschlag:** `feat(domain): seeded RNG, safe formula evaluator, skill and opposed checks (S02)`

**Nächste Session:** S03

---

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
