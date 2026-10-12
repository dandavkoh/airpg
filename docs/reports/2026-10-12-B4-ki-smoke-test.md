# Abschlussbericht B4 – Externer KI-Smoke-Test (S10)

> Datum: 2026-10-12 · Phase: B4 · Session: S10 · Status: **abgeschlossen**
> Übergabe: [progress.md](../progress.md). Roadmap: [backend.md B4](../roadmap/backend.md). Messwerte: [ai-provider-notes.md](../ai-provider-notes.md).

## 1. Ergebnis

Die KI-Schicht aus B3 funktioniert gegen einen echten Provider. Testmodell ist seit S10 **`nvidia_nim/z-ai/glm-5.3-flash`** über den NVIDIA-Endpunkt (Entscheidung des Nutzers). Das ursprünglich geplante Gratis-Modell `openrouter/google/gemma-4-31b-it:free` war während der ganzen Session upstream rate-limitiert (HTTP 429) und damit nicht messbar.

Annahme **A-04** ist für das neue Testmodell **bestätigt**: Text, Streaming, strukturierte Ausgaben, Kontext bis ca. 30k Tokens, deutsche Erzählung mit kanonischen Feldern.

## 2. Umgesetzt

| Datei | Inhalt |
|---|---|
| `backend/tests/smoke/test_external_ai.py` | Marker `external_ai`; Text, strukturiert ohne (10×) und mit (5×) `response_format`, Streaming, Kontext 8k/16k/32k (Abbruch beim ersten Fehler), Zug mit Sprache `de` über die echten Prompts. Skip ohne `RUN_EXTERNAL_AI_TESTS=1` in der Prozessumgebung (bewusst nicht aus `.env`) oder ohne Provider. `SMOKE …`-Ausgabezeilen mit Latenz und Tokens. |
| `docs/ai-provider-notes.md` | Messwerte pro Provider/Modell, ohne Secrets |
| `docs/architecture.md` | A-04 bestätigt, §7.7 Testmodell und Skip-Regel |
| `docs/roadmap/backend.md` | B4 Status und „Abweichungen (S10)“ |
| README, `AGENTS.md`, `backend/AGENTS.md`, `feature-parity.md` (FP-110-Notiz), `progress.md` | Status |

Keine Änderung an `app/`. Keine neuen Abhängigkeiten.

## 3. Nachweise

| Kriterium | Nachweis | Ergebnis |
|---|---|---|
| Smoke 1 Text | `test_text_reply` – 32 s | ✅ |
| Smoke 2 strukturiert ohne `response_format` | `test_structured_without_response_format` – 10/10 im ersten Versuch | ✅ |
| Smoke 2 strukturiert mit `response_format` | `test_structured_with_response_format` – 5/5 im ersten Versuch | ✅ |
| Smoke 3 Streaming | `test_streaming` – 11 Deltas | ✅ |
| Kontext 8k/16k/32k | `test_context_window` – 7 530 / 15 030 / 30 030 Prompt-Tokens, Code-Wort gefunden | ✅ |
| Zug mit Sprache `de` | `test_turn_in_german` – `Intent` `type=trivial`, `minutes=180`, Erzählung deutsch | ✅ |
| Latenz, JSON-Treue, Rate-Limits dokumentiert | `docs/ai-provider-notes.md` | ✅ |
| Höchstens ca. 35 Aufrufe | 25 Aufrufe im grünen Lauf (+ ca. 18 abgewiesene bei OpenRouter, 3 Proben Kimi/GLM) | ✅ |
| Keine Secrets in Notizen/Code | `git grep` nach Key-Mustern: nur Kanarienwerte der Tests | ✅ |
| Normale Suite offline, Smoke dort übersprungen | `uv run pytest -q` → 443 bestanden, 6 übersprungen (Grund angegeben) | ✅ |
| A-04 aktualisiert | Architektur §16 | ✅ |

**Validierung:** `ruff check` grün, `ruff format --check` grün (88 Dateien), `mypy app` strict grün (62 Dateien), `pytest -q` 443 bestanden / 6 übersprungen. Extern: `RUN_EXTERNAL_AI_TESTS=1 uv run pytest -m external_ai` → 6 bestanden (874 s).

## 4. Abweichungen

- **Testmodell gewechselt** (Nutzerentscheidung nach Stopp): OpenRouter-Gratis-Modell durchgehend 429 → NVIDIA `z-ai/glm-5.3-flash`. `moonshotai/kimi-k3` steht als Fallback in `AI_PROVIDERS`, ist aber mit 363 s für einen Einzeiler praktisch unbrauchbar.
- **`max_tokens` 2 000–4 000** in den Smoke-Tests: Das Reasoning-Modell antwortete bei 20 Tokens leer (`AIEmptyResponse`).
- Die Smoke-Tests überschreiben die Fähigkeitsprüfung des Gateways testweise, um beide `response_format`-Pfade zu messen (LiteLLM meldet für das Modell keine Schema-Unterstützung).

## 5. Übertrag nach B5

- Usage im Stream fehlt (Tokens 0): `stream_options={"include_usage": true}` setzen oder nachzählen (Budget, TI-09).
- `max_tokens` in Prompts großzügig wählen (Reasoning-Tokens).
- Latenz 22–78 s pro Aufruf → 1,5–2,5 min pro Zug: Streaming, Fortschrittsanzeige, Timeouts (`AI_TIMEOUT_SECONDS=120` reicht knapp).
- LiteLLM meldet keine Kosten für das Modell.
- Frontend-Secret-Scan (F0/I): Muster `nvapi-` ergänzen.

## 6. Nächste Phase

**B5 – Kernschleife (P0) und API v1**, beginnend mit S11.
