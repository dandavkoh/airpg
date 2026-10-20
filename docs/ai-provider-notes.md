# KI-Provider-Notizen

> Gemessene Eigenschaften konkreter Modelle. Keine Secrets: nur Provider-Name und Modellstring.
> Gemessen mit den Smoke-Tests (`backend/tests/smoke/`): `cd backend && RUN_EXTERNAL_AI_TESTS=1 uv run pytest -m external_ai -s`. Getestet wird nur der **erste** Eintrag in `AI_PROVIDERS`; jeder Test gibt `SMOKE …`-Zeilen mit Latenz und Tokens aus. Die Läufe kosten Geld bzw. Kontingent beim Provider.

## Empfehlung

**`nvidia_nim/nvidia/nemotron-3-ultra-550b-a55b`** über `https://integrate.api.nvidia.com/v1`, mit `"stream": true`:

```dotenv
AI_PROVIDERS=[{"name":"nvidia-nemotron","model":"nvidia_nim/nvidia/nemotron-3-ultra-550b-a55b","api_base":"https://integrate.api.nvidia.com/v1","api_key":"<key>","stream":true}]
```

## nvidia-nemotron · `nvidia_nim/nvidia/nemotron-3-ultra-550b-a55b` – empfohlen

Stand 2026-10-20.

| Prüfung | Ergebnis |
|---|---|
| Smoke-Suite | **12/12 grün** in 17 min |
| Text, Streaming | grün, 1–4 s |
| Strukturiert ohne / mit `response_format` | 10/10 bzw. 5/5 im ersten Versuch gültig, 2–18 s |
| Kontext 8k / 16k / 32k | grün, Code-Wort jeweils gefunden |
| Zug auf Deutsch | Deutung mit kanonischen Feldern (`minutes=180`, englische Enums), deutsche Erzählung |
| Kalender mit Jahreszeiten, NPC-Level-up, NPC-Details, Nachbarregion mit Fahrzeugschema | grün (Region 266 s) |
| Spielfluss im Docker-Container | neues Spiel 270 s, Züge 27–148 s (meist ein Versuch je Aufruf), Bewegung mit Ortsgenerierung 57–89 s |
| `litellm.supports_response_schema` | `False` → Schema im Prompt (funktioniert) |

Beobachtet: gelegentlich Schemaverletzungen in großen Plänen (5 statt höchstens 4 Regionsausgänge, Bonus auf ein nicht vorhandenes Attribut). Die Reparaturversuche (Standard 3) fangen das ab.

## nvidia-glm · `nvidia_nim/z-ai/glm-5.3-flash` – nicht empfohlen

Reasoning-Modell mit hoher, stark schwankender Latenz (22–230 s pro Aufruf, auch für Einzeiler).

| Prüfung | Ergebnis |
|---|---|
| Text, strukturiert (15/15 im ersten Versuch), Streaming, Kontext bis 32k | grün, aber 22–230 s pro Aufruf |
| Spielfluss (neues Spiel, Zug, Bewegung) | an guten Tagen grün: neues Spiel 26–34 min, Zug 5–9 min, Bewegung 20 min |
| Lauf 2026-10-20 | **rot**: zweimal kein neues Spiel (leere Antworten nach ~12 min, dann Schemaverletzungen); Smoke-Suite 9/12 (Zeitüberschreitung, Provider-Fehler) |

Befunde:

- **Unsichtbare Denk-Tokens.** Bei kleinem `max_tokens` kommt eine leere Antwort; manche Aufrufe verbrauchen 16 000 Tokens ohne Inhalt. `AI_MAX_TOKENS` großzügig lassen (Standard 16 000).
- **Ohne Streaming** beendet der NVIDIA-Endpunkt Anfragen nach ~5 min. Mit `"stream": true` laufen auch 10-Minuten-Aufrufe durch.
- **Usage im Stream** kommt nur mit `stream_options.include_usage` (setzt das Gateway).

## nvidia-kimi · `nvidia_nim/moonshotai/kimi-k3` – nur angetestet

Text grün, aber 363 s Latenz; eine zweite Probe rot nach 128 s. Für den Spielbetrieb so nicht brauchbar.

## openrouter · `openrouter/google/gemma-4-31b-it:free` – blockiert

Jeder Aufruf HTTP 429 „temporarily rate-limited upstream“ (Sperre beim Upstream-Anbieter des Gratis-Modells). Die Fehlerabbildung funktionierte korrekt (429 → `AIRateLimited`, Log ohne Key). Keine Fähigkeit messbar.

## LiteLLM-Hinweise

- Bei `nvidia_nim` entfernt `drop_params` die Option `max_retries`; das Gateway setzt sie ausdrücklich, damit der OpenAI-Client nicht zusätzlich selbst wiederholt.
- Für `ollama/…` fragt LiteLLM beim ersten KI-Bedarf den Modellserver nach seinen Fähigkeiten.
- Der Import von LiteLLM dauert rund 8 s (einmal beim Start).
