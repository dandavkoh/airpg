# Datenmodell

> Persistierter Spielzustand der neuen Anwendung (Phase B2). Code: `backend/app/domain/state.py` und die dort importierten Modelle.
> Abgeleitet aus den Legacy-Serialisierern (`legacy/docs/api/serialization.md`, `toJSON` von `Player`, `Thing`, `Location`, `Region`, `LocationExit`, `Quest`, `Faction`, `Tracker`, `MysteryBox`, `MysteryThread`, `ScheduledEvent`, `VehicleInfo`, `StatusEffect`) und geprüft gegen die 28 Legacy-Spielstände (S07, `tests/legacy_fixtures/`).
> Jede bewusste Abweichung vom Legacy-Modell steht in §4.

## 1. Grundsätze

- **Ein Aggregat, eine Datei.** `GameState` enthält alles, was eine Kampagne speichert, inklusive Verlauf (ADR-06). Legacy verteilte es auf bis zu 21 Dateien.
- **Jede Information an genau einer Stelle.** Legacy speicherte vieles doppelt (Ausgänge im Ort und global, NPCs im Ort und am Akteur, Ortslisten der Regionen, vollständige Item-Kopien in der Ausrüstung). Doppelte Angaben werden abgeleitet, nicht gespeichert.
- **IDs statt Namen.** Alle Verweise sind IDs nach `^[a-z0-9][a-z0-9-]{0,63}$`. Ausnahmen sind Daten über Dinge, die noch nicht existieren (Blueprints, Startfraktionen eines Weltprofils, Quest-Belohnungsitems). Sie sind als solche kommentiert.
- **Sprachneutral (TI-15).** Zahlen sind Zahlen, Dauern ganzzahlige Minuten, Spielzeit `GameTime{day_index, minute}`, echte Zeitpunkte ISO 8601 UTC, Kategorien englische Enum-Schlüssel. Kalenderverweise sind Indizes. Freitext (Namen, Beschreibungen) ist in der Kampagnensprache und wird vom Code nie geparst.
- **Strenges Lesen.** Gespeicherter Zustand wird immer mit `strict=True` validiert. Im laxen Modus würde Pydantic `"1.000"` als 1 lesen (Test `test_stored_state_is_read_strictly_so_localized_numbers_never_slip_in`).
- **Längengrenzen** (`app/domain/fields.py`): `Name` 1–200 Zeichen, `Text` ≤ 10 000, `LongText` ≤ 50 000, Verlaufseinträge ≤ 250 000. Die Grenzen sind großzügig nach oben aus den Fixtures abgeleitet (längste Beschreibung 3121, längste Profilanweisung 7502, längster Chat-Eintrag ~137 000 Zeichen).
- **Invarianten** werden beim Erzeugen und Laden geprüft (`GameState`-Validator). Nach Änderungen an Ort und Stelle prüft `invariant_violations(state)` erneut. Ein Zustand, der eine Invariante verletzt, wird nie gespeichert oder geladen.

## 2. `GameState`

| Feld | Typ | Herkunft (Legacy) |
|---|---|---|
| `schema_version` | int (aktuell 1) | `metadata.saveFileSaveVersion` (1.0–1.2) |
| `language` | BCP-47 | neu (NF-12) |
| `world` | `WorldProfile` | `setting.json` |
| `calendar` | `Calendar` | `calendarDefinition.json` |
| `time` | `GameTime` | `worldTime.json` |
| `rng` | `Rng` (SplitMix64-Zustand) | neu (TI-04, ADR-13) |
| `player_id` | Id | `metadata.playerId` |
| `actors` | Id → `Actor` | `allPlayers.json` |
| `things` | Id → `Thing` | `things.json` |
| `locations` | Id → `Location` | `gameWorld.json` `locations` |
| `regions` | Id → `Region` | `gameWorld.json` `regions` |
| `region_stubs` | Id → `RegionStub` | `pendingRegionStubs.json` |
| `exits` | Id → `Exit` | `gameWorld.json` `locations[*].exits` (+ `locationExits`) |
| `factions` | Id → `Faction` | `factions.json` |
| `skills` | Id → `SkillDefinition` | `skills.json` |
| `quests` | Id → `Quest` | `allPlayers.json[player].quests` |
| `trackers` | Id → `Tracker` | `trackers.json` |
| `scheduled_events` | Id → `ScheduledEvent` | `scheduledEvents.json` |
| `mystery_boxes`, `mystery_threads` | Id → … | `mysteryBoxes.json`, `mysteryThreads.json` |
| `history` | Liste `HistoryEntry` | `chatHistory.json` |
| `scenes` | Liste `SceneSummary` | `sceneSummaries.json` `scenes` |

Kampagnen-Metadaten (Name, Besitzer, Zeitstempel, Version, letzter Zug) stehen nicht im Zustand, sondern in `campaign.json` (Architektur §8.1, S06).

## 3. Invarianten

| Regel | Prüfung |
|---|---|
| Schlüssel = ID | Für jede Sammlung gilt `collection[k].id == k`. |
| Spieler | `player_id` existiert und ist kein NPC. |
| Verweise existieren | Ort, Region, Fraktion, Akteur, Skill, Ding, Ausgang, Regions-Stub, Mystery-Box, jeweils dort, wo ein Feld darauf zeigt (`state.py`). Der Verlauf ist ein Protokoll; seine Verweise werden nicht geprüft. |
| Genau ein Halter pro Ding | Jedes Ding liegt in genau einem Inventar, Handelsbestand, Ort oder Behälter, mit der Stapelmenge dort. Kein Ding ohne Halter, kein Behälter in sich selbst. |
| Ausrüstung | Slot existiert (`defs/gear_slots.yaml`). Das Item liegt im Inventar des Trägers und passt zum Slottyp. |
| Implantate (FP-181) | Item im Inventar, `implant_slot` passt, kein Item doppelt. |
| Module (FP-180) | Slot- und Modultypen stammen aus `world.module_slot_types`. Installierte Module sind Module, passen in freie Slots, liegen beim selben Halter wie das Basis-Item und stecken in höchstens einem Item. Ein Modul hat keine eigenen Slots. Nur ausrüstbare Items haben Slots. |
| Region | Jeder Ort hat genau eine Region (`region_id`). Ein noch nicht expandierter Stub darf zu einem `RegionStub` gehören (Eingang in eine noch nicht erzeugte Region; S07-Befund, in allen 28 Spielständen). Die Regionshierarchie ist zyklenfrei. |
| Ausgänge (FP-063) | Start und Ziel existieren. `bidirectional` verlangt die Rückrichtung, außer ein Ende ist ein noch nicht expandierter Stub (die Rückrichtung entsteht bei der Expansion, FP-062). |
| Kalender (FP-070) | Monats-, Jahreszeiten- und Feiertagsverweise zeigen auf existierende Indizes und Tage. |
| Tracker | Der Wert passt zur Art (Countdown → `until`, Fortschritt → `value` + `total`, …). |

## 4. Bewusste Abweichungen vom Legacy-Modell

Markierung der Quelle: **B** = BELEGT in den Legacy-Quellen bzw. in den Fixtures.

### 4.1 Struktur

| # | Legacy | Neu | Grund |
|---|---|---|---|
| D-01 | 21 Dateien pro Spielstand, nicht atomar (`Utils.js:1352`, B) | ein `state.json` plus `campaign.json` | Atomarität (TI-02, ADR-06) |
| D-02 | Ausgänge doppelt: im Ort (Schlüssel = Richtungsname) und global ohne Startort (B) | `exits` einmal, mit `from_location_id`/`to_location_id`; der Richtungsname entfällt | FP-063. Der globale Eintrag kannte seinen Startort nicht; im 1.0-Spielstand fehlten dort 23 von 30 Ausgängen (B, S07) |
| D-03 | Exit-Feld `type` („two-way“/„one-way“) neben `bidirectional` | nur `bidirectional` | In allen 28 Spielständen identisch (B, S05-Analyse) |
| D-04 | Exit-Felder `destinationRegion`, `relativeName`, `exitObject` | entfallen | abgeleitet bzw. Kopie |
| D-05 | `Location.npcIds` und `Actor.currentLocation` | nur `Actor.location_id` | doppelt; in allen Fixtures konsistent (B) |
| D-06 | `Region.locationIds` und `Location.regionId` | nur `Location.region_id` | doppelt; „genau eine Region pro Ort“ ist damit strukturell garantiert |
| D-07 | Stapelmenge am Ding (`Thing.count`), Halterlisten als ID-Listen (`inventory`, `thingIds`, `containedThingIds`, `barterInventory`) | Halter speichern `Id → Menge`; `Thing` hat keine Menge | eine Menge an genau einer Stelle; B1-Entscheidung „Inventar als ID → Menge“ |
| D-08 | `gear` mit vollständiger Item-Kopie pro Slot und Slotlabel als Schlüssel; `gearSlotsByType` | `gear: Slot-ID → Item-ID` (Slot-ID = Slug des Labels, `right-hand`) | Kopie und Slotliste sind abgeleitet (`defs/gear_slots.yaml`) |
| D-09 | Quests im Spieler-Datensatz, Index nach Name | `state.quests` nach ID | BUG-13; in den Fixtures hat nur der Spieler Quests (B) |
| D-10 | Bedürfnisleisten als vollständige Definition pro Akteur | `Actor.need_bars: Id → Wert`; Definitionen aus `defs/need_bars.yaml` | Definitionen sind Regeln, nicht Akteursdaten |
| D-11 | Mod-Zustand `modState` (Implantate, Zauber) | Kernfelder `Actor.implants`, `Actor.spells` | F-02, ADR-15 |
| D-12 | Modul-Felder als Mod-Erweiterung, Rückverweis `moduleInstalledOnItemId` | Kernfelder an `Thing`; der Rückverweis entfällt (aus `installed_module_ids` ableitbar) | F-02; eine Richtung genügt |
| D-13 | `causeStatusEffect`, `causeStatusEffects`, `causeStatusEffectOnTarget`, `causeStatusEffectOnEquipper` (Kopien) | `effects_on_target`, `effects_on_equipper` | vier überlappende Felder; `applyToTarget/applyToEquipper` bestimmt die Liste |
| D-14 | Kalenderverweise per Name (`seasonName`, `startMonth`, `month`) | Indizes | TI-15, IDs statt Namen |
| D-15 | Zeitpunkte als absolute Weltminute, Tageszeitbeschreibungen in Stunden (`timeOfDay`) | `GameTime`, Minuten | TI-15 |
| D-16 | Tracker-Wert als Anzeigetext („0/3“, „1 hour, 18 minutes“) | typisiert je Art; Countdown speichert das Ziel `until` | TI-15; Anzeige baut das Frontend |
| D-17 | `metadata.idCounters`, kompakte Zähler-IDs (`char_2`) | IDs mit Bindestrich; neue IDs vergibt die Anwendung (ULID) | ID-Muster ohne Unterstrich; Zähler sind ohne Nummernvergabe überflüssig |
| D-18 | Weltprofil: Mod-Einstellungen `modSettings.modules/implants` | `module_label`, `module_slot_types`, `implant_label` | F-02 |
| D-19 | `dangerLevel` fehlt in den Fixtures | `Location.danger_level` mit Default 1 | Feld aus `Location.getDetails` (FP-073); die Fixtures sind älter als das Feld |

### 4.2 Nicht übernommene Felder

| Feld (Legacy) | Grund | Wird gebraucht ab |
|---|---|---|
| `createdAt`, `lastUpdated` an fast allen Entitäten | Betriebsdaten ohne Spielwirkung | – |
| `imagePrompt`, `imageVariants`, `images.json` | Bildcache; Bilddateien sind nicht Teil der Fixtures. `image_id` bleibt erhalten | IMG-Phase |
| `maxHealth`, `unspentAttributePoints`, `unspentSkillPoints`, `needBarApplicability` | abgeleitet (B1) | – |
| `healthRegenAppliedAt`, `needBarRatesAppliedAt`, `elapsedTime` | Tick-Buchhaltung; Ticks bekommen die vergangenen Minuten übergeben (B1) | – |
| `partyMembersAddedThisTurn`, `…RemovedThisTurn`, `partyMembershipChangedThisTurn`, `consecutiveTravelActions`, `lastActionWasTravel`, `was_in_player_location_previous_round` | Zustand innerhalb eines Zuges | B5 (Zugprotokoll) |
| `partyMemoryHistorySegments`, `turnsSincePartyMemoryGeneration` | KI-Gedächtnisbuchhaltung | B6 (Erinnerungen) |
| `barterProfile`, `barterStockUpdatedAt`, `tradeRefusalExpiresAt` | in allen Fixtures `null` | B6 (FP-084) |
| `thingListViewPreferences` | UI-Einstellung | F-Phasen |
| `sexualTraits` | Inhalt der Mods `nsfw-boost`/`need-bar-lust` (EX-05) | – |
| `isInPlayerParty` (nur 18 Datensätze) | abgeleitet aus `party_member_ids` | – |
| Weltprofil: `calendarDefinition` (Kopie), `imagePromptPrefix*` bleiben, `modSettings.*.badgeImagePath` | Kopie bzw. UI-Asset | – |
| `metadata`: Zug-Zähler (`questCheckTurnCounter`, `housekeepingTurnCounter`, `plotSummaryTurnCounter`, …), `plotAnalysis`, `tonalScaleEvaluation*`, `offscreenNpcActivityState`, `enabledMods`, `summaryStyle`, `npcAliasesGenerated` | KI-Hintergrund-Buchhaltung bzw. Mod-Mechanik (EX-01) | B5/B6 entscheiden über einen Zugzähler in `campaign.json` |
| Stub-Felder `themeHint`, `settingDescription`, `regionName`, `regionAverageLevel`, `imageDataUrl`, `targetRegion*` (Kopie des Regions-Stubs) | Promptbausteine bzw. Kopien | – |
| Chat-Einträge: `metadata` (Debug-Zähler, Tool-Calls), `plausibility`, `checkResults`, `skillCheck`, `slopRemoval`, `summaryItems`, `toolCalls`, `travel`, `lastEditedAt` | Diagnose- und Zugdaten; der Eintrag selbst bleibt mit `kind` erhalten | B5 (Zugprotokoll `turns/`) |
| Chat-Einträge: `summaryTitle` („📋 Events – Player Turn“) | fester englischer Anzeigetext; Titel liefert das Frontend per i18n (F-04) | F-Phasen |
| Ding: `flags` („salvageable“, „crafting station“ …) | Kopie der Booleans `is_*`; in allen 28 Spielständen deckungsgleich (geprüft S07) | – |
| Ding: `metadata.*` (u. a. `ownerId`, `locationId`, `containerId`, Kopien der Hauptfelder) | Halter sind abgeleitet (D-07), der Rest sind Kopien; übernommen werden nur `properties`, `value`, `weight` | – |
| Akteur: flache Kopien `aiNotes`, `characterArc`, `goals`, `personalityNotes`, `personalityTraits`, `personalityType` | Kopien von `personality` | – |
| `sceneSummaries.entryIndexMap`, Szenen-Indizes, `chatSummaries.json` (leer in allen Fixtures) | abgeleitet bzw. leer | – |
| `pendingQuestConfirmations.json` | in keiner Fixture vorhanden | B6 (FP-090) |
| Quest: `rewardBenefits`, `rewardNotes`, `appliedRewardBenefitIds`, `giverName`/`giver` | in den Fixtures nicht vorhanden bzw. Kopie des Namens | B6 (FP-090) |
| `gameConfigOverride.yaml` | ersetzt durch typisierte `CampaignRules` (SEC-03, FP-105) | B5 |

## 5. Abbildung der Legacy-Spielstände (TI-12)

Der Loader `backend/tests/legacy_fixtures/loader.py` bildet die Formate 1.0 bis 1.2 auf dieses Modell ab.

- **Nur Testcode.** Er liegt bewusst unter `tests/` statt unter `app/persistence/` (Architektur §5 sah `persistence/legacy_fixtures.py` vor). Produktionscode kann ihn damit nicht importieren, und er landet nicht im Docker-Image.
- **Nur lesend.** Dateien werden nur zum Lesen geöffnet. Ein Test vergleicht die SHA-256-Hashes aller Quelldateien vorher und nachher. Zusätzlich prüft eine Session-Fixture, dass kein Test eine Datei im Repository anlegt oder ändert.
- **Lückenerkennung.** Jedes Legacy-Feld ist entweder abgebildet oder in einer `DROPPED`-Liste aufgeführt (Gründe §4.2). Ein unbekanntes Feld ist eine Lücke und lässt den Test scheitern.
- **Gleicher Prüfweg wie im Betrieb.** Das Ergebnis geht als JSON durch `GameState.model_validate_json(strict=True)`, inklusive aller Invarianten.
- **Abbildungsregeln:**
  - IDs: Kleinbuchstaben, `_` → `-` (`char_2` → `char-2`); Skills, Attribute und Dispositionstypen werden zum Slug ihres Namens (`Sleight of Hand` → `sleight-of-hand`, `comfort_fear` → `comfort-fear`).
  - Ausgänge kommen aus den Orten (dort steht der Startort); die globale Liste wird nur auf fehlende Einträge geprüft.
  - Stapelmengen wandern vom Ding zum Halter (D-07).
  - Statuseffekte: `duration` `null` oder `-1` = dauerhaft; sonst Restdauer in Minuten. `appliedAt` ist in allen Fixtures `null`; ein gesetzter Wert wäre eine Lücke.
  - Format 1.0 → 1.1: Bedürfniswerte × 10 wie `Utils.#migrateLegacyNeedBarValuesToCurrentScale`. Format 1.1 → 1.2 (kompakte Zähler-IDs) braucht keine Umsetzung, weil alte lange IDs gültige neue IDs ergeben.
  - Weltprofil-Sprache und Kampagnensprache: `en` (Legacy war nur englisch). RNG-Zustand: 0 (Legacy speicherte keinen Seed).

## 6. Ergebnisse des Testkorpus (S07)

**28 von 28 Spielständen** werden geladen. Für Akteure, Dinge, Orte, Regionen, Fraktionen, Tracker, geplante Ereignisse, Mysteries und Verlaufseinträge stimmen die Zahlen mit `metadata.json` überein. Ausgänge stimmen mit den in den Orten gespeicherten Ausgängen überein. `totalLocationExits` zählte die globale Liste, die im 1.0-Spielstand 7 statt 30 und in `cross-region-expanded-frost-march` 71 statt 77 Einträge hat (D-02). Jeder Spielstand übersteht danach einen Roundtrip durch `JsonCampaignRepository`.

Größe und Dauer: Der größte neue `state.json` ist 1,4 MB (`random-scheduled-events`; das Legacy-Verzeichnis hat 4,3 MB). Speichern inklusive strenger Prüfung dauert ca. 33 ms, Laden ca. 36 ms (lokal gemessen, 2026-10-12). Die Grenze von 100 ms aus der Roadmap (Risiko A-03) ist nicht erreicht.

**Gefundene Lücken und Entscheidungen**

| # | Befund | Entscheidung |
|---|---|---|
| G-01 | Eingangs-Stubs einer noch nicht erzeugten Region tragen deren ID als `regionId` (alle 28 Spielstände) | ins Modell aufgenommen: Stub-Orte dürfen zu einem `RegionStub` gehören (§3) |
| G-02 | Verlaufseinträge mit `summaryTitle`, `toolCalls`, `travel`, `lastEditedAt` | begründet weggelassen (§4.2) |
| G-03 | Format 1.0 speichert Bedürfniswerte im alten Maßstab (0–100 statt 0–1000) | Skalierung wie Legacy beim Lesen |
| G-04 | `RegionStub.locationIds` (1 Fall) | abgeleitet aus `Location.region_id` (D-06) |
| G-05 | Implantate und Zauber (`modState`) sind in allen Fixtures leer; 76 Implantat-Items existieren, keins ist eingesetzt | Modell nach Legacy-Code und Doku (FP-181/182); keine Korpusdaten zum Gegenprüfen |

**Dokumentierte Reparaturen** (der Loader zählt jede; der Test lässt nur diese Arten zu)

| Reparatur | Anzahl | Grund |
|---|---|---|
| Platzhalter-Statuseffekt entfernt | 1438 in 27 Spielständen | Effekte ohne jede Wirkung mit Name „N/A“ (Beschreibung z. B. „No active effects.“, „None“); sie tragen keine Information |
| ungültige Modul-Slots entfernt | 21 in 20 Spielständen | Slottyp `configured-slot-type` (Platzhalter aus der Doku) bzw. Slots an einem nicht ausrüstbaren Ding. Legacy lehnte beides beim Schreiben ab und warnte beim Laden nur (`modules.md`). |
| verwaiste Stub-Herkunft entfernt | 15 in 15 Spielständen | `originLocationId` zeigt nach einer Regionsexpansion auf einen nicht mehr existierenden Ort; reiner Generierungshinweis |
| Akteurs-Skill nachregistriert | 1 in 1 Spielstand | Skill („Ticket Verification“) am Akteur, aber nicht in `skills.json`; Legacy registrierte unbekannte Skills zur Laufzeit (BUG-06) |
| nicht-numerischer Item-Wert ignoriert | 2 in 1 Spielstand | `metadata.value` = „N/A“ |

Weitere Legacy-Inkonsistenzen, die der Korpus **nicht** zeigt: kein Ding mit zwei Haltern, kein Ding ohne Halter, `npcIds` und `currentLocation` sowie `locationIds` und `regionId` überall deckungsgleich, Exit-`type` und `bidirectional` überall gleich. Ein einziger bidirektionaler Ausgang ohne Rückrichtung führt von einem Stub weg (1.0-Spielstand) und ist nach §3 erlaubt.
