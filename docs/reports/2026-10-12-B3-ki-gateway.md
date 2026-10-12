# Abschlussbericht B3 – KI-Gateway (S08–S09)

> Datum: 2026-10-12 · Phase: B3 · Sessions: S08, S09 · Status: **abgeschlossen**
> Übergabe: [progress.md](../progress.md). Roadmap: [backend.md B3](../roadmap/backend.md). Architektur: [§7](../architecture.md#7-ki-provider-architektur).

## 1. Ergebnis

Das Backend hat jetzt eine austauschbare, sichere KI-Schicht über LiteLLM:
- Provider-Konfiguration für externe und selbstgehostete Anbieter;
- Fehlerhierarchie, Retries, Fallback, Nebenläufigkeitslimits und Budget;
- strukturierte Ausgaben mit Reparatur-Retry;
- Jinja2-Prompts, ein Fake-Gateway für Tests und `GET /api/v1/ai/health`.

Alles ist **offline** getestet: gegen einen gemockten HTTP-Transport, durch den der echte LiteLLM-Code läuft. Kein echter Provider wurde aufgerufen; das folgt in B4 (eigene Freigabe, eigene Session). Noch kein Spielablauf nutzt das Gateway; die Verdrahtung kommt mit der Zug-Pipeline in B5.

## 2. Umgesetzt

| Datei | Inhalt |
|---|---|
| `ai/providers.py` | `AI_PROVIDERS`/`AI_ROUTES` validiert (eindeutige Namen, Routen nur auf bekannte Provider, `null` deaktiviert), `fallback_chain`, Felder `prefill` und `system_prompt_append` |
| `ai/gateway.py` | `TextRequest`/`StructuredRequest`, Ergebnisse mit Usage und Kosten, `AIError`-Hierarchie (als `AppError` → Problem Details), `AIGateway`-Protokoll, `LiteLLMGateway` (`complete_text`, `stream_text`, `complete_structured`), `run_structured`, `extract_json` |
| `ai/fake.py` | `FakeGateway`: Antworten und Fehler pro Zweck, Skriptdatei, `assert_consumed` |
| `ai/budget.py` | Aufrufe pro Zug (inkl. Reparatur-Retries), Hintergrund-Lane abschaltbar und nachrangig |
| `ai/prompts/` | `system.j2`, `base_context.j2`, `tasks/{intent,narration,extract_changes}.j2` (aus `legacy/prompts/`) |
| `ai/schemas/intent.py` | Erstes KI-Schema `Intent` (aus `plausibility-check.njk`) |
| `api/v1/ai.py`, `application/health.py` | `GET /api/v1/ai/health`: Namen, Modelle, Routen, Feldpfade; keine Keys, kein `api_base`, kein Aufruf |
| `tests/conftest.py` | Netzwerksperre auch für DNS; jeder Versuch lässt den Test scheitern |

Neue Abhängigkeiten, exakt gepinnt: `litellm==1.105.0`, `jinja2==3.1.6`.

## 3. Nachweise

| Kriterium | Nachweis | Ergebnis |
|---|---|---|
| Timeout | `test_timeout_is_retried_then_raises_ai_timeout` | ✅ |
| 429 mit `Retry-After` | `test_rate_limit_carries_retry_after` | ✅ |
| 5xx, begrenzte Versuche | `test_server_error_is_retried_a_bounded_number_of_times` | ✅ |
| Verbindungsfehler | `test_connection_error_raises_ai_unavailable` | ✅ |
| Modell nicht gefunden | `test_unknown_model_raises_model_not_found` | ✅ |
| Leere Antwort | `test_empty_answer_raises_empty_response`, `test_after_the_repair_attempt_a_controlled_error_is_raised[empty]` | ✅ |
| Kein JSON / Schemafehler (genau ein Reparatur-Retry) | `test_after_the_repair_attempt_a_controlled_error_is_raised[no-json]`, `[schema-error]`, `test_invalid_answer_is_repaired_once_with_error_feedback` | ✅ |
| Stream-Abbruch, Stream-Stillstand | `test_stream_abort_raises_ai_unavailable`, `test_stalled_stream_raises_ai_timeout` | ✅ |
| Fallback auf zweiten Provider (Text und Stream) | `test_fallback_to_second_provider`, `test_stream_falls_back_when_the_first_provider_cannot_open` | ✅ |
| Budget überschritten | `test_calls_per_turn_are_capped_and_reset_per_turn`, `test_gateway_enforces_the_budget_before_calling`, `test_repair_retries_count_against_the_turn_budget` | ✅ |
| Selbstgehostet (Ollama, OpenAI-kompatibel ohne Key) | `test_self_hosted_providers_without_key_are_parsed`, `test_keyless_self_hosted_provider_never_uses_environment_keys` | ✅ |
| Lokalisierte Werte abgelehnt (`"2 Stunden"`, `"1.000"`, Datumstext) | `test_intent_rejects_localized_values` (10 Fälle), `test_date_text_is_rejected_through_the_repair_path` (4 Fälle) | ✅ |
| Kanarien-Key nicht in Logs, Exceptions, `/ai/health` | `test_canary_key_is_not_in_errors_or_logs`, `test_ai_health_lists_names_models_and_routes_but_no_secrets` | ✅ |
| Prompt-Snapshots | `test_prompt_matches_snapshot` (5 Prompts) | ✅ |
| Keine Netzverbindung in der Suite | Fixture `_block_network`; Gegenprobe `test_the_suite_notices_network_access_even_when_it_is_swallowed` | ✅ |
| Docker-Image baut und startet | `docker build` grün; im Container `/api/v1/health` und `/api/v1/ai/health` → 200 | ✅ |

## 4. Tests

- `uv run ruff check .`, `ruff format --check .`, `mypy app` (strict, 62 Dateien): grün.
- `uv run pytest -q`: **443 bestanden**, 0 übersprungen (Beginn B3: 375). Davon 68 für die KI-Schicht.

## 5. Wichtige Befunde

- **LiteLLM loggte an der Redaktion vorbei.** Es hängt eigene Klartext-Handler an seine Logger. Die Records laufen jetzt durch die redigierende JSON-Ausgabe, erst ab WARNING.
- **Fremde Keys aus der Umgebung.** Ohne `api_key` hätte LiteLLM auf Variablen wie `OPENAI_API_KEY` zurückgegriffen. Keyless-Einträge senden jetzt den Platzhalter `"none"`.
- **Netzzugriffe beim Import und bei Fähigkeitsprüfungen:**
  - Beim Import lädt LiteLLM eine Preisliste aus dem Netz. Das ist jetzt abgeschaltet.
  - Für `ollama/…` fragen `supports_response_schema` und `get_supported_openai_params` den Modellserver unter seiner Standardadresse. Die Prüfung läuft jetzt einmal pro Provider beim ersten Aufruf, in einem Thread.
  - Die verschärfte Netzwerksperre hat das aufgedeckt.
- **Nebenläufigkeit:** LiteLLMs `max_parallel_requests` lehnt überzählige Aufrufe ab, statt zu warten. Router-Cooldowns hätten den einzigen Provider nach einem Fehler 5 s gesperrt. Deshalb laufen Fallback und Semaphor pro Provider im Gateway, und die Cooldowns sind aus.
- **Kosten der Abhängigkeit:** Der Import von LiteLLM dauert ca. 8 s. Nur `app/ai/gateway.py` importiert es.

## 6. Paritätsstatus

- MIGRATED:
  - FP-110, FP-111, FP-112, FP-113, FP-114, FP-115, FP-116, FP-117, FP-119, FP-125;
  - TI-09, TI-10.
- Basis vermerkt, bleiben PLANNED:
  - TI-05 (UI und Spielstände folgen);
  - TI-15 (ein Test pro `ProposedChange`-Schema in S11).

## 7. Abweichungen von der Planung

- Eigener Fallback statt `Router(fallbacks=…)`, Cooldowns aus (Architektur §7.3).
- Zusätzliche Provider-Felder `prefill`, `system_prompt_append`; Platzhalter-Key für keyless Provider (§7.1).
- `AIError` ist ein `AppError`; `AICancelled` folgt mit dem SSE-Abbruch in B5 (§7.2).
- `run_structured` gemeinsam für beide Gateways. Fähigkeitsprüfung beim ersten Aufruf. Das Budget zählt Reparatur-Retries mit (Roadmap B3).
- `game_state` ist bis B5 ein vorgerenderter Text. Das Änderungsschema für `extract_changes` folgt in S11. Erstes Schema ist `Intent`.
- Kein Recorder für Smoke-Läufe (FP-117 nennt ihn optional).

## 8. Offen und Überträge

- **B4:**
  - Smoke-Tests gegen den echten Provider mit Skip-Logik für `external_ai`;
  - `docs/ai-provider-notes.md`;
  - Annahme A-04 aktualisieren.
  - Hinweis: Der Worktree hat keine eigene `.env`. B4 läuft deshalb im Hauptcheckout oder mit dort verfügbarer `.env`.
- **B5:**
  - Gateway aus `Settings` in der App verdrahten (ungültige Konfiguration → 503 `ai_unavailable`);
  - `Budget.end_turn` nach jedem Zug aufrufen;
  - Debug-Verzeichnis aus `AI_DEBUG_LOG_PROMPTS`;
  - `game_state` aus `GameState` bauen;
  - `AICancelled` beim SSE-Abbruch.
- **S11:**
  - `ProposedChange`-Schemas mit je einem Test gegen lokalisierte Werte;
  - das Schema für `extract_changes.j2`.

## 9. Nächster Schritt

Phase **B4, Session S10**: externer Smoke-Test in einer neuen Sitzung. Echte KI-Aufrufe sind dort freigabepflichtig.
