# Abschlussbericht B2 – Spielzustand, Persistenz, Legacy-Testkorpus (S05–S07)

> Datum: 2026-10-12 · Phase: B2 · Sessions: S05, S06, S07 · Status: **abgeschlossen**
> Übergabe: [progress.md](../progress.md). Roadmap: [backend.md B2](../roadmap/backend.md). Datenmodell: [data-model.md](../data-model.md).

## 1. Ergebnis

Das Backend hat jetzt ein vollständiges, aus dem Altprojekt abgeleitetes Spielzustandsmodell (`GameState`) mit Invarianten und eine sichere Dateipersistenz: atomares Schreiben, Snapshots, Papierkorb und Migrationen. Das Modell bildet alle 28 Legacy-Spielstände ab. Spiel-API, Zugablauf und KI fehlen noch (B3–B5).

## 2. Umgesetzt

| Datei | Inhalt |
|---|---|
| `domain/fields.py` | Gemeinsame Feldtypen mit Längengrenzen, BCP-47-Sprache |
| `domain/world/time.py` | `GameTime{day_index, minute}`, nur vorwärts |
| `domain/world/calendar.py` | Kalender mit Indizes statt Namen |
| `domain/world/{location,exits,region,profile,scheduled_events}.py` | Orte, Stubs, Fahrzeuge, Ausgänge (einmal gespeichert), Regionen, Regions-Stubs, Wetter, Weltprofil mit Sprache und Modul-Slottypen, geplante Ereignisse |
| `domain/items/thing.py` | Dinge ohne eigene Stapelmenge; Behälter, Ernte, Module (FP-180), Implantat-Slot (FP-181) |
| `domain/story/*.py` | Quests, Fraktionen, typisierte Tracker, Mysteries, Verlauf, Szenen |
| `domain/characters/{actor,spells}.py` | `Actor` mit allen persistierten Feldern, Implantate, Zauber (FP-182) |
| `domain/state.py` | `GameState` und `invariant_violations` |
| `persistence/json_store.py` | `atomic_write`, `safe_path`, `move` |
| `persistence/repository.py` | `CampaignRepository` (Protokoll) und `JsonCampaignRepository` |
| `persistence/migrations.py` | lineare `schema_version`-Kette |
| `tests/legacy_fixtures/` | Loader für Legacy 1.0–1.2 (nur Tests) und Korpus-Tests |
| `tests/conftest.py` | Session-Prüfung: kein Test schreibt ins Repository |

## 3. Nachweise

| Kriterium | Nachweis | Ergebnis |
|---|---|---|
| Roundtrip state → JSON → state identisch | `test_small_state_is_consistent_and_survives_a_json_roundtrip`, `test_state_roundtrips_through_the_store_unchanged`, 28 × `test_save_roundtrips_through_the_campaign_store` | ✅ |
| Abbruch vor `os.replace` hinterlässt alten Stand | `test_a_crash_before_replace_leaves_the_old_file_intact` (replace und fsync) | ✅ |
| Pfad-Angriffe abgewiesen | `test_path_attacks_are_rejected` (17 Fälle), `test_a_symlink_out_of_the_data_dir_is_rejected` | ✅ |
| 28/28 Legacy-Spielstände geladen, Zahlen = `metadata.json` | `test_save_loads_and_entity_counts_match_its_metadata` (28) | ✅ |
| Quell-Hashes vorher = nachher | `test_loading_leaves_the_legacy_files_unchanged` | ✅ |
| Kein Test schreibt außerhalb `tmp_path` | Session-Fixture `_no_writes_outside_tmp_path`; Gegenprobe schlägt an | ✅ |
| Snapshot-Rotation, Restore | `test_snapshots_rotate_into_the_trash`, `test_restore_replaces_the_state_after_snapshotting_the_current_one` | ✅ |
| Migration mit Snapshot vorher | `test_migrations_run_in_order_on_a_copy`, `test_loading_an_old_format_snapshots_first_and_writes_the_new_format` | ✅ |
| Sprachneutrale gespeicherte Daten (TI-15) | `test_stored_state_is_read_strictly_so_localized_numbers_never_slip_in`, Sprach-Tests | ✅ |
| Jede Abweichung vom Legacy-Modell dokumentiert | `data-model.md` §4 (D-01–D-19, verworfene Felder), §6 (Lücken G-01–G-05, Reparaturen) | ✅ |
| README beschreibt Backup und Wiederherstellung | README „Docker“ (Datenverzeichnis, Snapshot, Papierkorb, `campaign_corrupt`) | ✅ |
| `legacy/` unverändert | `git status legacy` leer | ✅ |

## 4. Tests

- `uv run ruff check .`, `ruff format --check .`, `mypy app` (strict, 55 Dateien): grün.
- `uv run pytest -q`: **375 bestanden**, 0 übersprungen (Beginn B2: 242). Davon 37 Zustandsmodell, 37 Persistenz, 59 Legacy-Korpus.
- Abdeckung `app/domain` + `app/persistence`: 99 %.
- Messung: größter Spielstand 1,4 MB; Speichern ca. 33 ms, Laden ca. 36 ms (Grenze 100 ms).

## 5. Wichtige Befunde

- **Lokalisierte Zahlen:** Pydantic liest im laxen Modus `"1.000"` als 1. Gespeicherter Zustand wird deshalb immer strikt gelesen und vor dem Schreiben strikt zurückgelesen.
- **Stubs in noch nicht erzeugten Regionen** (alle 28 Spielstände): Das Modell erlaubt jetzt, dass ein Stub-Ort zu einem `RegionStub` gehört.
- **Legacy-Datenfehler:** Die Fixtures enthalten 1438 Platzhalter-Effekte, 21 ungültige Modul-Slots, 15 verwaiste Stub-Herkünfte und einen nicht registrierten Skill. Der Loader repariert sie dokumentiert und gezählt.
- **Doppelte Speicherung im Altprojekt:** Der 1.0-Spielstand speicherte 7 von 30 Ausgängen global, die übrigen nur im Ort.

## 6. Paritätsstatus

- MIGRATED: FP-100, FP-102, TI-02, TI-12.
- Basis vermerkt (PLANNED): FP-060–063, FP-069, FP-070, FP-080, FP-090, FP-092, FP-101, FP-180–182, TI-11, TI-15, NF-06.

## 7. Abweichungen von der Planung

- `domain/commands.py` entsteht erst in B5 (keine ungenutzte Abstraktion).
- Der Legacy-Loader liegt unter `tests/legacy_fixtures/` statt in `app/persistence/`.
- Repository-Methoden heißen `list_campaigns` und `create`. Snapshot-IDs haben Bindestriche. Rotierte Snapshots kommen in den Papierkorb. `campaign_corrupt` liefert HTTP 500.
- FP-104 (`SettingsRepository`) bleibt bei B6. Der Lock pro Kampagne (TI-11) gehört zu B5.

## 8. Nächster Schritt

Phase **B3, Session S08**: KI-Gateway, vollständig offline mit Fake-Provider. Echte KI-Aufrufe brauchen erst in B4 eine eigene Freigabe.
