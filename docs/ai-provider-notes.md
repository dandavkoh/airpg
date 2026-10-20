# KI-Provider-Notizen

> Gemessene Fähigkeiten der konfigurierten Modelle (Architektur §7.7, Roadmap B4). Keine Secrets: nur Provider-Name und Modellstring.
> Smoke-Tests: `backend/tests/smoke/test_external_ai.py`, Lauf mit `RUN_EXTERNAL_AI_TESTS=1 uv run pytest -m external_ai -s` (nur nach Freigabe). Getestet wird nur der **erste** Eintrag in `AI_PROVIDERS`. Jeder Test gibt `SMOKE …`-Zeilen mit Latenz und Tokens aus.

## Ergebnis S51 (2026-10-20): Abnahme mit echter KI

**Empfehlung: `nvidia_nim/nvidia/nemotron-3-ultra-550b-a55b`** (gleicher Endpunkt und Key wie `nvidia-glm`) als ersten Eintrag in `AI_PROVIDERS`. Der Wechsel ist eine Entscheidung des Nutzers in S51; die `.env` wurde nicht geändert, die Läufe nutzten eine Überlagerung nur für die Sitzung.

| Modell | Lauf | Ergebnis |
|---|---|---|
| `nvidia_nim/z-ai/glm-5.3-flash` | Spielfluss im Container, 2 Läufe (je 1 Reparaturversuch) | **rot**: neues Spiel 502 `ai_invalid_output` nach 34 bzw. 38 min (zwei leere Antworten zu je ~12 min, dann 5 statt höchstens 4 Regionsausgänge; im zweiten Lauf fehlende Felder, fehlendes `weather`, gesperrter Name) |
| `nvidia_nim/z-ai/glm-5.3-flash` | `pytest -m external_ai`, parallel zum Spielfluss | 9 bestanden, 3 rot in 1:56 h: `test_text_reply` (Zeitüberschreitung), `test_structured_without_response_format` (3 von 10 nach Provider-Fehlern), `test_new_game_turn_and_move…` (502 wie oben) |
| `nvidia_nim/nvidia/nemotron-3-ultra-550b-a55b` | Spielfluss, 1 Reparaturversuch | rot: Startinventar mit Bonus auf `perception` (kein Attribut) wurde erst beim Anwenden abgelehnt (422) → Codefehler, behoben (`thing_problems`); danach Startregion: Fahrzeughalt an unbekanntem Ort, Reparatur mit 5 Regionsausgängen → 502 |
| `nvidia_nim/nvidia/nemotron-3-ultra-550b-a55b` | Spielfluss, **3 Reparaturversuche** (wie Legacy) | **grün**: neues Spiel 270 s, Züge 27–148 s (meist 1 Versuch je Aufruf), Bewegung mit Ortsgenerierung 89 s |
| `nvidia_nim/nvidia/nemotron-3-ultra-550b-a55b` | `pytest -m external_ai` | **12 bestanden** in 16:52 min: strukturiert 10/10 und 5/5 im ersten Versuch, Kontext 8k/16k/32k, Kalender, NPC-Level-up, NPC-Details, Nachbarregion mit Fahrzeugschema (266 s), neues Spiel (300 s), Zug (77 s), Bewegung (57 s) |

Befund: Mit glm-5.3-flash ist das Spiel heute nicht zuverlässig startbar (leere Antworten nach ~16 000 Reasoning-Tokens, Schemaverletzungen). Mit nemotron ist es flüssig spielbar.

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

## B8-Smoke (2026-10-14) · `nvidia_nim/z-ai/glm-5.3-flash`

Alle Smoke-Tests (`tests/smoke/`, mit Freigabe des Nutzers), dazu neu `test_external_b8.py` für die Prompts aus B6–B8 auf der deterministischen Demo-Kampagne. Lauf 1: 12 Tests, 8 grün, 1 h 23 min; danach gezielte Wiederholungen.

| Prüfung | Ergebnis |
|---|---|
| Text, strukturiert (15/15 im ersten Versuch, beide Pfade), Streaming, Kontext 8k/16k/32k | grün; 75–230 s pro Aufruf (S10: 22–78 s) |
| Token-Zählung im Stream (B8-11) | grün: 15 → 271 Tokens gemeldet (S10 ohne `include_usage`: 0) |
| Kalender mit Jahreszeiten-Texten (B8-07), Fortschritt `receiving` (B8-10) | grün: jede Jahreszeit mit `vegetation`/`interior`, 8 Fortschrittsereignisse, 262 s |
| NPC-Level-up `npc_progression` (B8-03) | grün: 3 Fähigkeiten, Attribute +3, Skillpunkte verteilt, 87 s |
| NPC-Details `npc_details` (B8-09) | grün: Klasse, Rasse, 4 Ziele, 3 Gegenstände, 443 s |
| Regionsgenerierung mit `vehicles` (B8-08) | Lauf 1 rot: Das Modell führte eine Regionsausfahrt zurück zur bekannten Region, die Prüfung lehnte den Namen zweimal ab. **Behoben** wie Legacy `connectExistingRegion`. Danach zweimal grün (619 s und 644 s), einmal mit einem Fahrzeug „large“ ohne Route; eine Reparatur wegen eines zusätzlichen Felds `description` je Ort |
| Zug auf Deutsch | Lauf 1 rot (Zeitüberschreitung nach 120 s), Wiederholung grün (Deutung 20 s, Erzählung 61 s) |
| B5-Lauf (neues Spiel, Zug, Bewegung) | zweimal rot beim neuen Spiel: einmal leere Antwort, einmal leere Antwort und danach ein flach geschachtelter Plan (Regionsfelder oben statt unter `region`). In B5 war derselbe Lauf grün; das freie Modell ist beim großen Startplan unzuverlässig |

**Nachtrag 2026-10-15:** Wiederholung des B5-Laufs nach den Umbauten (Start in kleinen Antworten, leere Antwort ohne Reparaturverbrauch, Zusatzfelder ignoriert, erfundene Routine-Orte verworfen): **neues Spiel grün** (2 023 s; eine leere Antwort neu gestellt, eine Reparatur wegen fehlender Felder der Startregion, deutsches Intro). Der Zug danach scheiterte: Die Extraktion lief dreimal (zwei LiteLLM-Wiederholungen) in die Zeitgrenze von 120 s (`AI_TIMEOUT_SECONDS`). Nicht gestreamte Aufrufe eines langsamen Modells brauchen eine höhere Grenze oder Streaming.

**Nachtrag 2026-10-15, mit Streaming pro Provider (`"stream": true`): B5-Lauf grün** (1 h 04 min). Neues Spiel 2 040 s (zwei Reparaturen, je nur der betroffene Teil: fehlende Felder der Startregion, dann das Wetter). Zug 518 s, abgeschlossen: Deutung 84 s, Erzählung 276 s, Extraktion 158 s (ohne Streaming über der Grenze von 120 s); angewandt Gegenstand, Disposition, Zeit; ein Ereignis wegen unbekannter Referenz abgelehnt. Bewegung in einen unerkundeten Ort 1 258 s (eine Reparatur wegen doppeltem Ortsnamen, eine leere Antwort der NPC-Erinnerungen ohne Reparaturverbrauch neu gestellt).

**Bewertung:** Die neuen Prompts funktionieren mit dem kleinen freien Modell. Unzuverlässig ist der große Startplan (Startregion, Fraktionen, Startinventar, Fähigkeiten in einem Aufruf): leere Antworten und Schachtelungsfehler. Eine leere Antwort verbraucht den einen Reparaturversuch.

## nvidia-kimi · `nvidia_nim/moonshotai/kimi-k3` – nur angetestet

Zweiter Eintrag in `AI_PROVIDERS` (Fallback). Probe 1: Text grün, aber **363 s** Latenz (≈ 3 × 120 s Timeout, vermutlich zwei stille Router-Retries nach Timeout). Probe 2: rot nach 128 s (Ursache nicht protokolliert). Für den Spielbetrieb so nicht brauchbar; nicht weiter gemessen.

## openrouter · `openrouter/google/gemma-4-31b-it:free` – blockiert

Lauf 2026-10-12, 17:00–17:29 UTC: jeder Aufruf HTTP 429 „temporarily rate-limited upstream“ (Sperre beim Upstream-Anbieter des Gratis-Modells, nicht am Key-Kontingent). Ca. 18 Anfragen, keine Tokens. Die Fehlerabbildung im Gateway funktionierte dabei korrekt (429 → `AIRateLimited`, Log ohne Key). Keine Fähigkeit messbar.
