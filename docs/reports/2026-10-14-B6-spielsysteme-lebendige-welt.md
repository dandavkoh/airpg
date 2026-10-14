# Bericht B6 – Spielsysteme und lebendige Welt (2026-10-14)

Sessions: S22, S23, S25, S27, S29, S30, S32, S34, S35, S36, S38, S40, S41. Commits: keine (legt der Nutzer an).

## 1. Erledigt

| Session | Inhalt | Parität |
|---|---|---|
| S22 | Kalender mit Tagesabschnitten, regionales Wetter (Seed-RNG, Vererbung), Kalender-Endpunkte | FP-070, FP-071 |
| S23 | Geplante Ereignisse und Zufallsereignisse über validierte Vorschläge am Ereignisort | FP-018, FP-072; BUG-09 |
| S25 | Kampf aus der Deutung, Flächenangriffe, NPC-Züge mit getrennten Limits, Spielende | FP-095, FP-096, FP-097; BUG-14 |
| S27 | Party, Dispositionen, Beziehungen, Fraktionen und Ansehen, Aliase, Erinnerungen | FP-040, FP-041, FP-044, FP-045, FP-046, FP-054, FP-092 |
| S29 | Stapel, Behälter mit Seed-Inhalt, Crafting in vier Modi | FP-081, FP-082, FP-083 |
| S30 | Handel und Feilschen mit persistierten Sitzungen | FP-084; BUG-12 |
| S32 | Item-Module, Implantate, Zauber mit Mana | FP-180, FP-181, FP-182 |
| S34 | Quest-Angebote, Belohnungen genau einmal, Quest-Checks, Housekeeping, Tracker | FP-014, FP-053, FP-090, FP-091; BUG-13 |
| S35 | Präfixe, Zug-Sperren, Aktionsvorschläge, Fähigkeitswahl | FP-006, FP-007, FP-009, FP-015, FP-020, FP-034 |
| S36 | Sprachlisten en/de, Slop-Erkennung mit begrenztem Rewrite, Szenenzusammenfassungen, Kurzbeschreibungen, Hintergrundjobs | FP-021, FP-022, FP-023, FP-025, FP-079; NF-12 (Backend) |
| S38 | Schnellreise mit Serverprüfung, Favoriten, Karten-Endpunkte | FP-065, FP-066, FP-067; BUG-08 |
| S40 | Tagesabläufe, deterministische Bewegung mit Reisezeit | NF-14 Teil I |
| S41 | Ziele, Besorgungen und Offscreen-Aktionen wichtiger NPCs mit Budget | FP-029; NF-14 Teil II |

## 2. Validierung

- `uv run ruff check .`, `uv run ruff format --check .`: grün (165 Dateien).
- `uv run mypy app`: grün (109 Dateien).
- `uv run pytest`: **885 bestanden, 7 übersprungen** (externe Smoke-Tests ohne `RUN_EXTERNAL_AI_TESTS`), 59 s.
  - `tests/unit`: 583, `tests/integration`: 143, `tests/api`: 100, Legacy-Korpus und Übrige: 59.
- Seit B5: 630 → 885 Tests. Kein echter KI-Aufruf in dieser Phase.

## 3. Akzeptanzkriterien

| Kriterium | Nachweis |
|---|---|
| Hintergrundjobs und Offscreen-Aktionen überschreiten das KI-Budget nie | `test_background_jobs_never_exceed_their_budget`, `test_offscreen_respects_the_background_budget_and_is_reproducible` (abgeschaltet → 0 Aufrufe, Deckel `background_calls`, laufender Zug → 0) |
| NPC-Simulation mit festem Seed reproduzierbar, Bewegung kostet Reisezeit | `test_the_simulation_is_reproducible_and_leaves_the_rng_alone`, `test_home_at_night_at_work_by_day_and_the_walk_takes_its_time`; Besorgung mit Reisezeit in `test_important_characters_act_at_the_checkpoints_through_the_same_validation` |
| Offscreen-Vorschläge laufen durch dieselbe Validierung | ebd.: Änderungen gehen durch `apply_changes` am Ort des NPCs; ungültige werden mit demselben Ergebnis abgelehnt wie im Zug; Änderungen am Spieler und fremde Akteure werden verworfen |
| Sprachlisten en + de, fehlende Sprache → Detektor aus | `test_lists_exist_for_english_and_german`, `test_a_missing_language_switches_the_detectors_off_and_says_so` |
| BUG-08, -09, -12, -13, -14 behoben | `test_fast7_bug08_invalid_targets_are_refused_before_any_change`, `test_bug08_no_route_means_no_travel`, `test_bug09_a_region_without_seeds_does_not_block_the_global_pools`, `test_bug12_a_session_survives_save_and_reload_and_then_expires`, `test_bug13_quests_with_the_same_name_stay_apart`, `test_bug14_hostile_npcs_act_up_to_their_own_limit` |
| Legacy-Szenarien nachgebaut oder begründet | COMBAT-1..3, EVENT-1/2/5–8, FAST-1..4/7, NEED-1..6/8, PROG-2..8, REL-1..6/8, TIME-1..4; Abweichungen und Verschiebungen je Session in `progress.md` (FAST-5/6, TIME-6 → S42; TIME-5 → S44; PROG-1 → B7; REL-7 existiert nicht) |
| Jedes Feature des Umfangs MIGRATED oder mit Einschränkung dokumentiert | `feature-parity.md`; offen mit Begründung: FP-026, FP-048 (Backend fertig, Anzeige in S18/S19), NF-12 (UI), NF-14 (Anzeige S42), TI-14, EX-03 (Überträge, keine Session in der B6-Liste) |

## 4. Abweichungen von der Planung (alle in Roadmap B6 „Abweichungen“ begründet)

- KI-Schritte als ein Aufruf statt Legacy-Toolschleifen: Ereignisse, Crafting, NPC-Züge, Erinnerungen, Offscreen.
- Wetter wird beim Zeitfortschritt gewürfelt, nicht beim Lesen.
- Quest-Angebote liegen im Spielstand, Belohnungen genau einmal; der kreative Modus `!` braucht `game_master_mode`.
- Tagesabläufe ohne Verbrauch des Kampagnen-RNG; bei langen Sprüngen zählt nur der letzte Tagesabschnitt.
- Offscreen: Positivliste der Änderungsarten, nichts erreicht den Spieler; keine wöchentliche Variante.
- Spielstand: nur additive Felder mit Standardwerten (z. B. `in_combat`, `quest_offers`, `barter_sessions`, `offscreen_checked`, `Actor.routine/journey/important`), daher kein `schema_version`-Sprung; alte Stände laden unverändert (Legacy-Korpus grün).

## 5. Offen und Überträge

- TI-14: Fortschritt der Generierung per SSE und Wiederaufnahme.
- EX-03: optionale Bedürfnis-Overlays als Daten.
- S42: „Während du weg warst“, Gerüchte, bekannte Aufenthaltsorte (FAST-5/6, TIME-6).
- B7: Spielleitermodus schaltbar, Levelaufstieg per Spielleiter (PROG-1), NPC-Level-ups (PROG-9, in S41 nicht umgesetzt), Story-Teleport, Kalender ersetzen, Item in Währung (FP-086).
- Abschluss-NPC-Zug nach einem Handel entfällt weiterhin.
- Fraktionen und Quests werden offscreen nur indirekt berührt (Gegenstände, Beziehungen, geplante Ereignisse). Eine Erweiterung ist über die Positivliste möglich.
- Kein Smoke-Test der B6-Prompts gegen einen echten Provider (braucht Freigabe).
- Frontend F0–F6 nicht begonnen.

## 6. Nächster Schritt

Backend B7 ab S43 (Spielleitermodus, Admin-Commands), oder der Frontend-Strang ab F0. Vorher empfohlen: ein freigegebener Smoke-Test der B6-Prompts mit dem echten Provider.
