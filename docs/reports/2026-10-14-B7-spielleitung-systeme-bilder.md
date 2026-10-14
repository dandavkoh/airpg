# Bericht B7 – Spielleitung, weitere Systeme, Bilder (2026-10-14)

Sessions: S43, S44, S45, S46. Commits: keine (legt der Nutzer an). Kein echter KI-Aufruf in dieser Phase.

## 1. Erledigt

| Session | Inhalt | Parität |
|---|---|---|
| S43 | Regeln pro Kampagne mit Spielleitermodus und `/rp`, 13 Admin-Werkzeuge, NPC-Liste für die Spielleitung, Präfixe `!!` und `@`/`@@`/`@@@`, Würfelsteuerung `<N>`/`<f>`, Eingaben während des Zugs (`awaiting_input`), Rückfrage der KI, Zugabbruch, Export | FP-005, FP-008, FP-010, FP-017, FP-019, FP-161 (Teil), FP-162, FP-166, FP-167 |
| S44 | Fahrzeuge mit Ankunft genau einmal, Ortsgefahr und feindliche Ankünfte, versteckte NPCs mit automatischer Probe, Suche, Verstecken und Aufdecken | FP-052, FP-068, FP-073; BUG-10 |
| S45 | Lorebooks (SillyTavern, Wortgrenzen, Budget), Mysteries mit Grenzen und Aufräumjob, Plotnotizen im Hintergrund, Story-Tools, Orts- und Regionsbearbeitung, Regeln editierbar | FP-024, FP-074, FP-075, FP-093, FP-094, FP-105, FP-161 |
| S46 | Bildjobs über den gerouteten Bild-Provider, sicherer Upload, Auslieferung, Porträts, Item in Währung, NPC-Bearbeitung | FP-049, FP-050, FP-086, FP-130, FP-131, FP-133 |

## 2. Validierung

- Eingangsprüfung (vor S43): ruff, format, mypy grün; `pytest` 890 bestanden, 8 übersprungen.
- Abschluss: `uv run ruff check .` und `uv run ruff format --check .` grün (183 Dateien), `uv run mypy app` grün (121 Dateien).
- `uv run pytest -q`: **986 bestanden, 8 übersprungen** (Windows, 104 s).
  - `tests/unit`: 601 (1 übersprungen: Symlink-Test ohne Windows-Entwicklermodus), `tests/integration`: 162, `tests/api`: 164, Legacy-Korpus und Smoke: 59 (7 übersprungen: externe Smoke-Tests ohne `RUN_EXTERNAL_AI_TESTS`).
- Seit B6: 890 → 986 Tests. Im Linux-Container ist die Suite in B7 nicht gelaufen.

## 3. Phasenspezifische Prüfungen und Akzeptanzkriterien

| Prüfung | Nachweis |
|---|---|
| Alle Admin- und Mutations-Werkzeuge ohne Spielleitermodus → 403, je Route | `test_every_admin_tool_needs_the_game_master_mode` (13 Werkzeuge), `test_gm_prefixes_need_the_game_master_mode` (`!`, `!!`, `@`, `@@`, `@@@`, `<N>`), `test_the_npc_list_is_game_master_knowledge`, `test_world_editing_needs_the_game_master_mode` (Orte, Regionen), `test_npcs_are_edited_only_by_the_game_master_and_validated`, `test_private_story_tools_need_the_game_master_mode` (Mysteries, Plot); jeweils Zustand unverändert |
| Upload: zu groß, falscher MIME, Polyglot abgewiesen | `test_uploads_that_are_too_big_mislabeled_or_polyglot_are_refused` (413, 415, 415, 404, nichts gespeichert), `test_broken_foreign_and_polyglot_files_are_refused` (9 Fälle: leer, Text, PNG+ZIP, Skript im PNG-Chunk, GIF mit HTML, JPEG mit Anhang, CRC, RIFF-Größe, SVG) |
| Lorebook-Matching mit Wortgrenzen und Budget | `test_keys_match_whole_words_only_and_case_as_configured`, `test_constants_priority_and_the_token_budget`, `test_matching_lore_reaches_the_prompt_of_the_scene`, `test_an_imported_lorebook_feeds_the_prompts_while_enabled` |
| Szenario TIME-5 | `test_time5_a_vehicle_arrives_exactly_once_when_its_time_comes`, `test_time5_a_trip_started_in_a_turn_ends_with_the_turn_that_crosses_its_eta` |
| Szenarien HIDE-* | HIDE-1/7 `test_hide1_hide7_one_automatic_check_on_the_first_shared_place`, HIDE-2/3 `test_hide2_hide3_an_explicit_search_rolls_against_the_hidden`, HIDE-4 `test_hide4_a_visible_character_hides_only_when_its_roll_wins`, HIDE-5/6 `test_hide5_hide6_attacking_or_dying_reveals_for_good`, HIDE-8 `test_hide8_concealment_survives_save_and_reload` |
| Keine automatischen Bildgenerierungen im Hintergrund | Bilder entstehen nur über `POST …/images/requests`; `test_a_portrait_is_painted_on_request_from_a_written_prompt` prüft, dass ein Zug keinen Bildaufruf macht; die Hintergrundjobs rufen keine Bild-Route auf |
| Ohne Bild-Provider sauber deaktiviert | `test_without_an_image_provider_pictures_are_cleanly_disabled` (`/images/status` false, 503 `images_disabled`, Upload geht weiter) |
| BUG-10 korrigiert | `test_hostiles_wait_at_a_dangerous_place_the_player_returns_to`, `test_hostiles_return_only_to_a_visited_place_with_room` |
| Weitere Szenarien | ALT-3 (`!!`), ALT-4..6 (`@`), ALT-7 (`<f>`), ALT-11 (Abbruch eines wartenden Wurfs), PROG-1 (`test_prog1_a_game_master_level_up_opens_the_next_ability_choice`); EVENT-* seit S23 (`tests/integration/test_events.py`) |
| Akzeptanzkriterien „wie B6“: Budget, Validierung, Reproduzierbarkeit | neue Hintergrundjobs (`plot`, `mysteries`) laufen im Hintergrund-Lane mit `background_calls`; alle KI-Änderungen (`vehicle_departs`, `danger_level`, `hide`, `mystery`, `@`-Antworten, feindliche Ankünfte) gehen durch `apply_changes` bzw. Commands mit Invarianten; je neuer Änderungsart vier Fälle in `test_proposals.py` |

## 4. Abweichungen von der Planung

Begründet in der [Backend-Roadmap B7, „Abweichungen (B7)“](../roadmap/backend.md); Architektur §7.2, §9.1, §9.2, §9.3, §10, §12 nachgezogen. Kurz:

- Regeln pro Kampagne schon in S43 (`GameState.rules`, additiv), `PUT …/rules` ohne Spielleitermodus (es ist der Schalter).
- 403 `game_master_mode_required` statt 422, auch für `!`.
- Slash-Befehle als typisierte Admin-Werkzeuge über IDs; `/time` nur vorwärts; `/respec_skills` ohne KI.
- `/rp` als Schalter `rp_mode`; `@`-Präfixe als ein strukturierter Aufruf; `\` entfällt.
- Fahrzeuge ohne Fahrzeug-Regionen und ohne KI-Generierung; feindliche Ankünfte in einer Transaktion (BUG-10).
- Lorebooks pro Kampagne; Mysteries ohne Extra-Prompt; Plot-Prompts als ein Aufruf; Lesen von Mysteries und Plot nur im Spielleitermodus.
- Bilder: zwei neue Gateway-Mitglieder, Upload als Rohdaten statt `multipart` (keine neue Abhängigkeit), Jobs im Speicher.
- Keine neuen Abhängigkeiten. Keine `schema_version`-Änderung: alle neuen Felder sind additiv mit Standardwerten (`rules`, `lorebooks`, `plot`, `mysteries_checked`, `Region.danger_modifier`), wie in B6.

## 5. Offen und Überträge

> **Nachtrag 2026-10-14:** Alle Punkte unten (und die offenen Überträge aus B4–B6) sind als **Arbeitsliste B8** (B8-01 bis B8-16) in der [Backend-Roadmap](../roadmap/backend.md) gesammelt. FP-028, FP-068, FP-070, FP-081, FP-130 und FP-162 stehen deshalb wieder auf `PLANNED` mit Rest-Verweis.

- **Nicht in S43–S46:** NPC-Level-ups (PROG-9), Story-Teleport, Kalender ersetzen (aus B6 notiert), FP-028/FP-029 aus dem B7-Umfang (S41/S42), FP-160 (Client, F7).
- NPC-Fertigkeiten nach `/respec_skills` neu verteilen (Legacy per KI).
- KI-Generierung von Fahrzeugen, Fahrzeug-Regionen, ausstehende Regionen als Fahrziel.
- Bildjobs überleben keinen Neustart (ponytail); Polyglot-Schutz per Signatur statt Neukodierung (ponytail).
- Kein Provider-Smoke-Test für die neuen Prompts (`generic_prompt`, `hostile_arrival`, `plot_analysis`, `mystery_cleanup`, `image_prompt`) und keiner für Bilder; braucht Freigabe.
- Frontend: Spielleiter-UI, Slash-Befehle, Story-Tools, Lorebooks (F7, S47).

## 6. Commit-Vorschläge

Ein Sammelcommit:

`feat(backend): B7 game master tools, vehicles, danger and hostile arrivals, hidden NPCs, lorebooks, mysteries, plot notes, story tools, images`

oder je Session (siehe [progress.md](../progress.md)).

## 7. Nächste Phase

B8 (Härtung und Paritätsabnahme Backend) oder das Frontend ab F0; S42 (F6) steht noch aus.
