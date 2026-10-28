# Datenmodell

> Persistierter Spielzustand. Code: `backend/app/domain/state.py` und die dort importierten Modelle. Ablage auf der Platte: [Architektur §8](architecture.md#8-persistenz).

## 1. Grundsätze

- **Ein Aggregat, eine Datei.** `GameState` enthält alles, was eine Kampagne speichert, inklusive Verlauf; es wird als `state.json` atomar geschrieben.
- **Jede Information an genau einer Stelle.** Was sich ableiten lässt (NPCs eines Orts, Orte einer Region, Rückrichtung von Wegen, maximale Gesundheit, freie Punkte), wird abgeleitet, nicht gespeichert.
- **IDs statt Namen.** Alle Verweise sind IDs nach `^[a-z0-9][a-z0-9-]{0,63}$`. Ausnahmen sind Daten über Dinge, die noch nicht existieren (Blueprints, Startfraktionen eines Weltprofils, Quest-Belohnungsitems); sie sind im Code kommentiert.
- **Sprachneutral.** Zahlen sind Zahlen, Dauern ganzzahlige Minuten, Spielzeit `GameTime{day_index, minute}`, echte Zeitpunkte ISO 8601 UTC, Kategorien englische Enum-Schlüssel, Kalenderverweise Indizes. Freitext (Namen, Beschreibungen) ist in der Kampagnensprache und wird vom Code nie geparst.
- **Strenges Lesen.** Gespeicherter Zustand wird immer mit `strict=True` validiert; im laxen Modus würde Pydantic `"1.000"` als 1 lesen (Test `test_stored_state_is_read_strictly_so_localized_numbers_never_slip_in`).
- **Längengrenzen** (`app/domain/fields.py`): `Name` 1–200 Zeichen, `Text` ≤ 10 000, `LongText` ≤ 50 000, Verlaufseinträge ≤ 250 000.
- **Invarianten** werden beim Erzeugen und Laden geprüft (`GameState`-Validator) und nach Änderungen erneut (`invariant_violations(state)`). Ein Zustand, der eine Invariante verletzt, wird nie gespeichert oder geladen.
- **Formatänderungen** nur mit neuer `schema_version`, Migration und Test (`persistence/migrations.py`).

## 2. `GameState`

| Feld | Typ | Inhalt |
|---|---|---|
| `schema_version` | int | Format des Zustands; aktuell 4 (1 → 2: die nie gelesene Regel `faction_count` entfällt, die Fraktionszahl setzt `world.default_faction_count`; 2 → 3: `combat` kommt dazu, `null`, ein laufender Kampf würfelt die Initiative beim nächsten Zug; 3 → 4: NPC-Beziehungen `relationships` entfallen und werden als neueste Erinnerungen „Name: Text“ übernommen, die Regel `max_memories_to_recall` geht in `max_memories` auf, Erinnerungen und Ziele werden auf das gekürzt, was der Prompt zeigt) |
| `language` | BCP-47 | Erzählsprache der Kampagne |
| `world` | `WorldProfile` | Setting, Ton, Prompt-Bausteine, Startwerte, `ui_theme`, Modul- und Implantat-Begriffe |
| `rules` | `CampaignRules` | Formeln, Grenzen, Intervalle, Spielleitermodus |
| `calendar` | `Calendar` | Monate, Wochentage, Jahreszeiten, Feiertage (Indizes, Namen in der Kampagnensprache) |
| `time` | `GameTime` | aktuelle Spielzeit |
| `rng` | `Rng` | SplitMix64-Zustand |
| `player_id` | Id | der Spieler |
| `actors` | Id → `Actor` | Spieler und NPCs: Werte, Fertigkeiten, Fähigkeiten, Gesundheit, Bedürfnisse, Inventar, Ausrüstung, Implantate, Zauber, Persönlichkeit (höchstens 4 Ziele), Erinnerungen (höchstens `rules.max_memories`, Standard 10; der Prompt zeigt alle, neue NPCs bekommen 3–5 aus ihrer Vergangenheit), Dispositionen, Tagesablauf |
| `things` | Id → `Thing` | Gegenstände und Kulissen: Art, Seltenheit, Stufe, Wert, Gewicht, Slot, Boni, Wirkungen, Behälter, Module |
| `locations` | Id → `Location` | Orte mit Region, Beschreibung, Gefahr, Wetterlage, Fahrzeug, Dingen |
| `regions` | Id → `Region` | Regionen, verschachtelt, mit Wetter und Blueprints |
| `region_stubs` | Id → `RegionStub` | noch nicht erzeugte Regionen hinter einem Eingang |
| `exits` | Id → `Exit` | Wege mit Start, Ziel, Reisezeit, `bidirectional` |
| `factions` | Id → `Faction` | Fraktionen, Rufstufen, Beziehungen |
| `skills` | Id → `SkillDefinition` | Fertigkeiten der Kampagne |
| `quests` | Id → `Quest` | Quests mit Zielen, Belohnungen, Status |
| `trackers` | Id → `Tracker` | Countdowns und Fortschrittsanzeigen |
| `scheduled_events` | Id → `ScheduledEvent` | geplante Ereignisse |
| `mystery_boxes`, `mystery_threads` | Id → … | Mysterien und ihre Fäden |
| `combat` | `Combat` \| null | laufender Kampf (Regeln §14.1): Runde, Initiativereihenfolge (`Combatant`: Wurf, Würfel, Bonus, Vorteil/Nachteil, Attributwert, überrascht, Reaktion verbraucht), bereitgehaltene Aktion des Spielers; nur mit `in_combat` |
| `history` | Liste `HistoryEntry` | Verlauf (Eingaben, Erzählung, Ereignisse, Berichte bei der Rückkehr) |
| `scenes` | Liste `SceneSummary` | Szenenzusammenfassungen für den Kontext |

Kampagnen-Metadaten (Name, Besitzer, Zeitstempel, Version, letzter Zug) stehen nicht im Zustand, sondern in `campaign.json`. Das Zugprotokoll liegt pro Zug unter `turns/`.

## 3. Invarianten

| Regel | Prüfung |
|---|---|
| Schlüssel = ID | Für jede Sammlung gilt `collection[k].id == k`. |
| Spieler | `player_id` existiert und ist kein NPC. |
| Verweise existieren | Ort, Region, Fraktion, Akteur, Fertigkeit, Ding, Ausgang, Regions-Stub, Mystery-Box, jeweils dort, wo ein Feld darauf zeigt. Der Verlauf ist ein Protokoll; seine Verweise werden nicht geprüft. |
| Genau ein Halter pro Ding | Jedes Ding liegt in genau einem Inventar, Handelsbestand, Ort oder Behälter, mit der Stapelmenge dort. Kein Ding ohne Halter, kein Behälter in sich selbst. |
| Ausrüstung | Slot existiert (`defs/gear_slots.yaml`); das Item liegt im Inventar des Trägers und passt zum Slottyp. |
| Implantate | Item im Inventar, `implant_slot` passt, kein Item doppelt. |
| Module | Slot- und Modultypen stammen aus `world.module_slot_types`. Installierte Module passen in freie Slots, liegen beim selben Halter wie das Basis-Item und stecken in höchstens einem Item. Ein Modul hat keine eigenen Slots; nur ausrüstbare Items haben Slots. |
| Region | Jeder Ort hat genau eine Region. Ein noch nicht erzeugter Ort darf zu einem `RegionStub` gehören (Eingang in eine noch nicht erzeugte Region). Die Regionshierarchie ist zyklenfrei. |
| Ausgänge | Start und Ziel existieren. `bidirectional` verlangt die Rückrichtung, außer ein Ende ist ein noch nicht erzeugter Ort (die Rückrichtung entsteht bei der Erzeugung). Neue Wege sind immer beidseitig; `bidirectional: false` gibt es nur noch in älteren Spielständen. Die Karte zeichnet ein Wegepaar als eine Linie. |
| Kalender | Monats-, Jahreszeiten- und Feiertagsverweise zeigen auf existierende Indizes und Tage. |
| Tracker | Der Wert passt zur Art (Countdown → `until`, Fortschritt → `value` + `total`, …). |

## 4. Größe und Leistung

Ein Korpus großer Spielstände (`backend/tests/legacy_fixtures/`, nur lesend) prüft, dass das Modell Welten mit Hunderten Entitäten trägt. Der größte `state.json` darin hat 1,4 MB; Speichern inklusive strenger Prüfung dauert rund 33 ms, Laden rund 36 ms. Die Suite prüft zusätzlich, dass ein 4-MB-Spielstand in unter 100 ms geschrieben wird.
