# KI-Provider-Notizen

> Gemessene Fähigkeiten der konfigurierten Modelle (Architektur §7.7, Roadmap B4). Keine Secrets: nur Provider-Name und Modellstring.
> Smoke-Tests: `backend/tests/smoke/test_external_ai.py`, Lauf mit `RUN_EXTERNAL_AI_TESTS=1 uv run pytest -m external_ai -s` (nur nach Freigabe). Getestet wird nur der **erste** Eintrag in `AI_PROVIDERS`. Jeder Test gibt `SMOKE …`-Zeilen mit Latenz und Tokens aus.

## Ergebnis S10 (2026-10-12)

Testmodell ist seit S10 (Entscheidung des Nutzers) **`nvidia_nim/z-ai/glm-5.3-flash`** über `https://integrate.api.nvidia.com/v1`. Das ursprüngliche Gratis-Modell auf OpenRouter war nicht erreichbar (unten).

## nvidia-glm · `nvidia_nim/z-ai/glm-5.3-flash` – **grün**

Lauf 2026-10-12, ca. 17:45–18:00 UTC: `6 passed` in 874 s, 25 Aufrufe, kein Provider-Fehler, kein Reparatur-Retry.

| Prüfung | Ergebnis |
|---|---|
| Smoke 1 Text | grün, 32 s, 19 → 43 Tokens |
| Smoke 2 strukturiert ohne `response_format` | grün, **10/10** im ersten Versuch gültig, 0 Reparaturen, 22–34 s |
| Smoke 2 strukturiert mit `response_format` | grün, **5/5** im ersten Versuch gültig, 27–46 s |
| Smoke 3 Streaming | grün, 11 Deltas, 37 s. **Usage im Stream = 0** (LiteLLM liefert ohne `stream_options.include_usage` keine Tokens) |
| Kontext 8k / 16k / 32k | grün: 7 530 / 15 030 / 30 030 Prompt-Tokens, Code-Wort jeweils gefunden; 78 / 40 / 39 s |
| Zug mit Sprache `de` | grün: `Intent` mit `type=trivial`, `minutes=180` (9:00 → 12:00, ganzzahlig), Enums englisch, `reason` deutsch; Erzählung deutsch (2 551 bzw. 1 234 Prompt-Tokens, 47 s bzw. 66 s) |
| JSON-Treue | 15/15 im ersten Versuch (beide Pfade) |
| `litellm.supports_response_schema` | `False` → das Gateway setzt `response_format` nicht und nutzt Schema im Prompt (funktioniert, s. o.) |
| Rate-Limits | keine beobachtet (Pause 4 s zwischen Serienaufrufen) |
| Kosten | LiteLLM meldet keine Kosten für dieses Modell |

**Befunde für B5:**

- **Reasoning-Modell:** Es verbraucht unsichtbare Denk-Tokens. Bei `max_tokens=20` kam eine **leere** Antwort (`AIEmptyResponse`). `max_tokens` in Prompts deshalb großzügig setzen (Smoke: 2 000–4 000).
- **Latenz:** 22–78 s pro Aufruf, auch für Einzeiler. Ein Zug mit 3 Aufrufen dauert etwa 1,5–2,5 min. Streaming der Erzählung und Fortschrittsanzeige sind Pflicht; `AI_TIMEOUT_SECONDS=120` reicht knapp.
- **Usage im Stream fehlt:** Für Budget und Kostenprotokoll (TI-09) `stream_options={"include_usage": true}` setzen oder Tokens nachzählen.
- Kontext von mindestens 30k Tokens ist nutzbar; ein größeres Fenster wurde nicht getestet (Roadmap: Abbruch bei 32k).

## B5-Smoke (2026-10-13) · `nvidia_nim/z-ai/glm-5.3-flash`

`tests/smoke/test_external_play.py` (neues Spiel, Zug, Bewegung, Sprache `de`), 4 Läufe; Details im [Bericht B5 §6](reports/2026-10-13-B5-kernschleife-api.md).

- **Startregion:** 8 105 Ausgabe-Tokens, davon 6 139 Reasoning, in 227 s. Ein anderer Versuch verbrauchte 16 000 Tokens in ~10 min ohne Inhalt (leere Antwort). Die Reasoning-Länge schwankt stark.
- **Verbindung:** Nicht gestreamte Anfragen beendet der Endpunkt nach ~5 min (500). Gestreamt läuft auch ein 10-Minuten-Aufruf durch.
- **LiteLLM bei `nvidia_nim`:** `drop_params` entfernt `max_retries`, der OpenAI-Client wiederholt dann selbst. Behoben im Gateway.
- **Lauf 4 grün:** neues Spiel 1 550 s (1 Reparatur), Zug 305 s (3 Aufrufe: Deutung 30 s, Erzählung 244 s, Extraktion 30 s), Bewegung 492 s (1 Reparatur wegen doppeltem Namen).
- **Bewertung:** Für den Spielbetrieb zu langsam. Reasoning drosseln oder ein schnelleres Modell nutzen.

## nvidia-kimi · `nvidia_nim/moonshotai/kimi-k3` – nur angetestet

Zweiter Eintrag in `AI_PROVIDERS` (Fallback). Probe 1: Text grün, aber **363 s** Latenz (≈ 3 × 120 s Timeout, vermutlich zwei stille Router-Retries nach Timeout). Probe 2: rot nach 128 s (Ursache nicht protokolliert). Für den Spielbetrieb so nicht brauchbar; nicht weiter gemessen.

## openrouter · `openrouter/google/gemma-4-31b-it:free` – blockiert

Lauf 2026-10-12, 17:00–17:29 UTC: jeder Aufruf HTTP 429 „temporarily rate-limited upstream“ (Sperre beim Upstream-Anbieter des Gratis-Modells, nicht am Key-Kontingent). Ca. 18 Anfragen, keine Tokens. Die Fehlerabbildung im Gateway funktionierte dabei korrekt (429 → `AIRateLimited`, Log ohne Key). Keine Fähigkeit messbar.
