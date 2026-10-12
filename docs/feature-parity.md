# Feature-Parität – Inventar und Migrationsstatus

> Zentrales Dokument zur Funktionsparität zwischen dem Altprojekt `legacy/` (Node.js) und der Zielanwendung (`backend/` Python/FastAPI, `frontend/` React/TS).
> Stand: **Phase 1 (Planung) – 2026-10-11, aktualisiert mit den Entscheidungen E-02, E-04, F-01 bis F-04.** Noch nichts ist migriert, deshalb ist der Migrationsstatus überall `PLANNED`, `DEFERRED` oder `EXCLUDED`. S01 (2026-10-11) hat die Basis für TI-01, TI-06 und TI-13 gelegt (§12).

## 0. Wie dieses Dokument zu lesen ist

### Statuswerte

Quellstatus und Migrationsstatus stehen bewusst in getrennten Spalten.

| Feld | Wert | Bedeutung |
|---|---|---|
| **Quelle** | `IMPLEMENTED` | Im Legacy-Code vorhanden (Datei/Symbol angegeben), aber nicht durch einen Testlauf bestätigt. |
| | `VERIFIED` | Vorhanden, und die genannten Legacy-Tests liefen am 2026-10-11 grün (siehe §0.3). Das beweist nur das, was diese Tests prüfen. |
| | `PARTIAL` | Nur teilweise vorhanden. |
| | `MISSING` | Fehlt nach der Analyse. |
| | `UNKNOWN` | Noch nicht ausreichend untersucht. |
| **Migration** | `PLANNED` | Für die Zielarchitektur eingeplant (Tier siehe unten). |
| | `DEFERRED` | Bewusst auf nach dem Paritäts-Release verschoben; Begründung steht in der Zeile. |
| | `EXCLUDED` | Nicht migriert, mit Begründung. |
| | `MIGRATED` | In der Zielarchitektur umgesetzt und durch Tests nachgewiesen. |

### Prioritäts-Tiers (Ziel)

| Tier | Inhalt |
|---|---|
| **P0** | Kernschleife. Ohne das ist es kein spielbares Spiel: neues Spiel, Charakter, Welt, Bewegung, Zug mit Probe, Zustandsänderungen, Inventar, Quests, Speichern und Laden. |
| **P1** | Die großen Spielsysteme, die das Altprojekt ausmachen. Sie werden für die Parität benötigt. |
| **P2** | Sekundäre Systeme sowie Werkzeuge für Spielleitung und Story. Ebenfalls für die Parität benötigt. |
| **P3** | Komfort-, Wartungs- und Debugfunktionen. Paritätsrelevant nur, wenn hier nichts anderes steht. |

### Abkürzungen

- **Quellreferenzen** beziehen sich auf `legacy/`. Zeilennummern gelten für den Stand vom 2026-10-11.
- **Legacy-Tests** sind Dateinamen in `legacy/tests/` ohne die Endung `.test.js`.
- **Bestimmt durch:** `D` = Code entscheidet deterministisch. `L` = das Sprachmodell entscheidet. `D+L` = das Modell liefert die qualitative Einschätzung, der Code rechnet sie in Zahlen um.

### 0.3 Grundlage für den Status `VERIFIED`

Die Legacy-Suite wurde in einer Scratch-Kopie ausgeführt (`node --test tests/*.test.js`, Node v24.13.0). Das Original wurde dabei nicht verändert.

**Ergebnis: 2290 Tests, 2235 bestanden, 55 fehlgeschlagen**, verteilt auf 32 Dateien.

Ursachen der Fehlschläge:

- **Rund 22 Tests** brauchen Mods, die in dieser Kopie fehlen (`mods/modules`, `mods/implants`, `mods/nsfw-boost`).
- **Rund 11 Tests** brauchen lokale Konfigurations- oder Workflow-Dateien, die nicht im Repository liegen (`config.yaml`, Krea2-/Router-Profile).
- **Mehrere Tests** prüfen Quelltext-Ausschnitte (Source-Slice) und sind veraltet.
- **Echte Logikfehler**, belegt:
  - `player.status_effect_health_scaling`: 4 Tests
  - `player.incapacitated_status` und `incapacitate_command`
  - `utils.counter_id_migration`: `TypeError` in `status_effect_list.js:59`
  - `server.npc_starting_needs_parsing`

Ein Feature gilt nur dann als `VERIFIED`, wenn **alle** genannten Legacy-Tests grün waren. Wichtige Einschränkung: Viele Legacy-Tests schneiden Funktionen per `indexOf` aus `api.js` heraus und führen sie in `vm` aus. Sie prüfen also Teilverhalten, keine End-to-End-Flüsse.

### Testnachweis in der Zielarchitektur

Jeder Backend- und Frontend-Test, der ein Feature nachweist, trägt dessen ID:

- pytest: `@pytest.mark.feature("FP-012")`
- Vitest/Playwright: `"[FP-012] …"` im Testtitel

`MIGRATED` darf nur gesetzt werden, wenn mindestens ein grüner Test mit dieser ID existiert.

---

## 1. Spielzug und Aktionsauflösung (TURN)

**Abhängigkeiten:** CHR, WLD, AI, PER.

| ID | Feature und tatsächliches Verhalten | Quelle | Quelle-Status | Bestimmt durch | Ziel | Migration | Legacy-Tests | Akzeptanzkriterium (Ziel) |
|---|---|---|---|---|---|---|---|---|
| FP-001 | **Freitext-Aktion des Spielers.** Ein Text geht an `POST /api/chat`. Daraus wird ein Player-Action-Prompt mit Basiskontext erzeugt, die Antwort ist Prosa plus strukturierter `turnResult`. | `api.js:26056`, `prompts/base-context.xml.njk` | IMPLEMENTED | L | P0 | PLANNED | – (Szenarien in `tests/followup_api_playtest`) | `POST /api/v1/campaigns/{id}/turns` mit Text liefert Erzählung und einen Zustandsdiff. Mit dem Fake-Provider ist das Ergebnis deterministisch. |
| FP-002 | **Plausibilitätsprüfung und Ablehnung.** Unplausible Aktionen oder Aktionen, die fremde NPCs steuern, liefern `<rejected>`. Der Zug wird dann ohne Zustandsänderung abgebrochen. | `api.js` `parsePlayerActionProseFromXml`, `prompts/_includes/plausibility-check*.njk` | VERIFIED | L | P0 | PLANNED | `chat_tool_resolve_plausibility` | Ein abgelehnter Zug ändert keinen Zustand und erzeugt keinen Verlaufseintrag als Aktion. Die Antwort enthält eine verständliche Begründung. |
| FP-003 | **Fertigkeitsprobe.** Gewürfelt wird 1W20 + Skill + Attributbonus (doppelt, wenn der Skill fehlt) + Umstandsmodifikatoren, gegen einen DC aus einer Formel je Schwierigkeit und Ortslevel. Das Ergebnis wird über Margins und kritische Schwellen in Ergebnisgrade eingeteilt. `trivial` ist ein Auto-Erfolg, `implausible` ein Auto-Fehlschlag. | `server.js:11299` `resolveActionOutcome`, `:11116` `classifyOutcomeMargin`, `utils/dc-formulas.js`, `outcome-margin-formulas.js`, `critical-threshold-formulas.js`, `config.default.yaml` `formulas` | VERIFIED | D+L | P0 | MIGRATED (S02: `tests/unit/rules/test_checks.py`, `test_formulas.py`) | `utils.dc_formulas`, `utils.outcome_margin_formulas`, `utils.critical_threshold_formulas`, `server.dc_formula_outcome`, `skill_check_outcome_guidance` | Unit-Tests decken jede Schwierigkeit, jeden Ergebnisgrad und beide Kritisch-Schwellen ab, mit Seed-RNG. Bekannte Legacy-Fehler werden **nicht** übernommen (BUG-01, BUG-04, BUG-05). |
| FP-004 | **Vergleichende Probe.** Beide Seiten würfeln 1W20 mit ihren jeweiligen Werten. | `chat_tool_calls.js:2166` `resolveOpposedSkillCheck` | IMPLEMENTED | D+L | P0 | MIGRATED (S02: `tests/unit/rules/test_checks.py::test_opposed_*`) | – | Unit-Test: Gleichstand und Sieg bzw. Niederlage folgen der dokumentierten Regel. |
| FP-005 | **Inline-Würfelsteuerung.** `<N>` überschreibt den W20, `<f>` fordert eine interaktive Würfelanfrage per WebSocket an. | `api.js:925` `extractInlineRollControls` | VERIFIED | D | P2 | PLANNED | `api.forced_skill_check_rolls` | `<N>` ist nur im GM-/Debug-Modus erlaubt und auf 1–20 begrenzt (BUG-05). Eine interaktive Würfelanfrage ist als Zugzustand `awaiting_roll` modelliert. |
| FP-006 | **Präfix `#`.** Reiner Kommentar im Verlauf, ohne KI-Aufruf. | `api.js:27069` | IMPLEMENTED | D | P1 | PLANNED | – | Ein Kommentar erzeugt einen Verlaufseintrag, keinen KI-Aufruf und keine Zustandsänderung. |
| FP-007 | **Präfix `!` (Kreativmodus).** Autoritative Aktion ohne Plausibilitätsprüfung und ohne Probe. | `api.js` `isCreativeModeAction`, `prompts/_includes/creative-mode-action.njk` | IMPLEMENTED | L | P1 | PLANNED | – | Nur mit aktivem Spielleitermodus. Vorgeschlagene Änderungen laufen trotzdem durch die Validierung (Architektur §7.4). |
| FP-008 | **Präfix `!!` (erzwungenes Ereignis).** Der Text wird direkt als Ereignis ausgewertet, ohne Prosa. | `api.js:27109`, `:27913` | IMPLEMENTED | L | P2 | PLANNED | – | Wie FP-007. NPC-Züge und Zufallsereignisse werden übersprungen. |
| FP-009 | **Präfix `?` (Frage an den Erzähler).** Antwort ohne Ereignisse, NPC-Züge oder Slop-Pass. | `api.js`, `prompts/_includes/question.njk` | IMPLEMENTED | L | P1 | PLANNED | – (Szenario ALT-1) | Eine Frage verändert keinen Spielzustand (Test vergleicht den Zustandshash vorher und nachher). |
| FP-010 | **Präfixe `@`, `@@`, `@@@` (generischer Prompt mit Welt-Mutations-Tools).** Das ist ein Spielleiter-Werkzeug. | `api.js:540` `GENERIC_PROMPT_ONLY_BUILT_IN_CHAT_TOOL_NAMES` | IMPLEMENTED | L | P2 | PLANNED | – (Szenarien ALT-4/5/6) | Nur im Spielleitermodus. Alle Mutationen laufen über validierte Commands. |
| FP-011 | **Präfix `\`.** Prompt ohne Kontext und ohne Tools. | `api.js` | IMPLEMENTED | L | P3 | DEFERRED | – | Begründung: reines Debug-Werkzeug. Wieder aufnehmen, wenn ein Debug-Modus existiert. |
| FP-012 | **Ereignisprüfung (Event Checks).** Ein XML-Ereignisschema mit rund 56 Tags wird aus der Prosa extrahiert, danach wenden Handler Weltmutationen an: Gegenstände, NPCs, Status, Bedürfnisse, Schaden, Heilung, Tod, Währung, XP, Quests, Disposition, Fraktion, Gefahr, Zeit, Kampf usw. | `Events.js:3960-4060`, `:8790` `_parseXmlEventCheckResponse`, `prompts/_includes/events-xml-schema.njk` | VERIFIED | L→D | P0 | PLANNED | `events.xml_event_parser`, `events.xml_event_prompt_retry`, `api.event_check_sequencing` | Die KI liefert eine JSON-Liste von `ProposedChange`. Jeder Typ hat ein Pydantic-Schema, eine Fachvalidierung und Grenzen. Ungültige Vorschläge werden protokolliert und verworfen, nie teilweise angewendet (pro Zug atomar). |
| FP-013 | **Chat-Tools im Tool-Loop.** 47 Tools: Lookup, Mutation, Probenauflösung und andere, `max_tool_calls: 8`. | `chat_tool_calls.js` (13k LOC), `api.js` `runChatCompletionWithToolLoop` | VERIFIED | L→D | P0 | PLANNED | `chat_tool_resolve_attack`, `chat_tool_relationships`, `chat_tool_trackers`, `chat_tool_create_quest`, `chat_tool_schedule_event` | Wird **funktional** abgelöst: Lookups liefert das Backend über den Kontext, Proben werden in der Absichtsphase angefordert, Mutationen kommen als `ProposedChange`. Native Tool-Calls sind optional (Modellfähigkeit unbestätigt, A-04). |
| FP-014 | **Housekeeping-Prompt.** Pflegt Quests, Tracker und Beziehungen, alle 4 Event-Pässe. | `Events.js`, `prompts/_includes/housekeeping*.njk`, `config.default.yaml:64` | VERIFIED | L | P1 | PLANNED | `events.housekeeping_xml` | Läuft nach dem Intervall. Änderungen werden atomar über Validierung angewendet. |
| FP-015 | **Aktionsvorschläge.** Genau drei vorgeschlagene Aktionen, ohne Zustandsänderung. | `api.js:25985` `POST /api/chat/action-suggestions` | VERIFIED | L | P1 | PLANNED | `api.action_suggestions` | Der Endpunkt liefert genau drei Vorschläge oder einen klaren Fehler. Keine Zustandsänderung. |
| FP-016 | **Echtzeit-Fortschritt und Streaming.** Erzählung und Prompt-Fortschritt kommen per WebSocket. | `RealtimeHub.js`, `api.js:2732` `createStreamEmitter`, `public/js/chat.js` | PARTIAL | D | P1 | PLANNED | `llmclient.prompt_progress` (grün); `llmclient.streaming_completion` (**rot**) | SSE-Stream pro Zug mit den Ereignissen `progress`, `narration_delta`, `turn_completed`, `error`. Ein Abbruch der Verbindung verliert keinen Zustand, der Zug lässt sich danach per GET abrufen. |
| FP-017 | **Prompt abbrechen und wiederholen.** | `api.js:55883-55990`, `LLMClient.js:1341` | VERIFIED | D | P2 | PLANNED | `llmclient.cancel_all` | Ein Abbruch vor dem Commit verändert keinen Zustand. Ein Retry ist idempotent. |
| FP-018 | **Zufallsereignisse.** Seeds kommen aus `random_events/*.txt` sowie aus Orts- und Regions-Seeds, gewürfelt wird nach Häufigkeit. | `api.js:20598` `maybeTriggerRandomEvent`, `random_events/` | VERIFIED | D+L | P1 | PLANNED | `random_event_seed_generation_config` | Wahrscheinlichkeiten mit Seed-RNG getestet. Eine leere Region blockiert die globalen Pools **nicht** (BUG-09). |
| FP-019 | **Rückfrage der KI an den Spieler (`requestUserInput`).** | `chat_tool_calls.js`, Config `chat_tools.request_user_input_enabled` | VERIFIED | L | P2 | PLANNED | `request_user_input_tool` | Wird als Zugzustand `awaiting_input` mit Antwort-Endpunkt modelliert. |
| FP-020 | **Zug-Sperren.** Offene Questangebote oder eine ausstehende Fähigkeitswahl blockieren Züge (409). | `api.js` `/api/chat`, `/api/player/move` | IMPLEMENTED | D | P1 | PLANNED | – (Szenario PROG-2) | Die API liefert 409 mit einem maschinenlesbaren Fehlercode `pending_choice`. |
| FP-021 | **Slop- und Wiederholungsreduktion.** Slopwords (ppm), N-Gramme, Regexe und eigene Wörter des Settings werden erkannt, dann schreibt ein Rewrite-Prompt den Text um. | `server.js` `analyzeSlopwordsForText`, `api.js` `applySlopRemoval`, `collectSlopNgrams`, `defs/slopwords.yaml` | VERIFIED | D+L | P1 | PLANNED | `api.slop_regex_filter`, `api.slop_hidden_history`, `server.slop_regexes`, `slop_remover_forbidden_tropes_prompt` | Detektoren als reine Funktionen getestet. Der Rewrite hat eine Versuchsobergrenze, und am Ende wird immer Text ausgeliefert. |
| FP-022 | **Verbotene Tropen im Prompt.** | `BannedTropes.js`, `defs/banned_tropes.yaml` | VERIFIED | D | P1 | PLANNED | `banned_tropes_base_context` | Der Prompt-Render-Test enthält die Tropen-Liste. |
| FP-023 | **Kontextkompression.** Eintragszusammenfassungen (Batch) und Szenenzusammenfassungen ersetzen ältere Historie. | `SceneSummaies.js`, `api.js:15454`, Config `summaries`, `recent_history_turns` | VERIFIED | L | P1 | PLANNED | `base_context_scene_summary_partition`, `api.scene_summary_nonblocking` | Der Kontext bleibt unter einem konfigurierbaren Token-Budget. Die Zusammenfassung läuft im Hintergrund und blockiert keinen Zug. |
| FP-024 | **Hintergrund-Plotprompts.** Plot-Zusammenfassung, Expander, Plotanalyse, ergänzende Story-Infos, Tonal-Scale. | `api.js:10651`, `:10734`, `:11298`, Config `plot_analysis`, `tonal_scale_evaluation` | PARTIAL | L | P2 | PLANNED | `plot_prompt_intervals` (grün), `api.plot_analysis_scheduling` (**rot**) | Läuft im Hintergrund nach Intervall, mit Kostenbudget (TI-10). Schreibrechte nur über validierte Vorschläge. |
| FP-025 | **Spieler-Prompt-Guidance.** Freitext, der in den Basiskontext eingeht. | `api.js:128`, `GET/PUT /api/player/prompt-guidance` | VERIFIED | D | P1 | PLANNED | `player.prompt_guidance`, `api.player_prompt_guidance`, `base_context_player_guidance` | Persistiert und taucht im gerenderten Prompt auf. |
| FP-026 | **Strukturierte Zugergebnisse.** Zustandsdiff und Ereignisbenachrichtigungen. | `public/js/turn-state-diff-drawer.js`, `docs/api/common.md` | IMPLEMENTED | D | P1 | PLANNED | – | Die Zugantwort enthält eine typisierte Liste angewandter Änderungen. Die UI zeigt sie gruppiert an. |
| FP-027 | **Spiel-Intro** nach dem Spielstart. | `slashcommands/game_intro.js`, `prompts/_includes/game-intro*.njk` | IMPLEMENTED | L | P0 | PLANNED | – | Ein neues Spiel liefert eine Eröffnungsszene im Verlauf. |
| FP-028 | **„While you were away“** bei Rückkehr an einen Ort nach Ablauf einer Zeitschwelle. | `api.js:29972`, Config `while_you_were_away_threshold_minutes` | IMPLEMENTED | L | P2 | PLANNED | – (Szenarien FAST-5, TIME-6) | Läuft genau einmal bei Überschreiten der Schwelle. |
| FP-029 | **NPC-Aktivität abseits der Szene**, täglich und wöchentlich. | `api.js:30215`, Config `offscreen_npc_activity_*` | IMPLEMENTED | L | P2 | PLANNED | – | Hintergrundjob mit Kostenbudget. |

## 2. Charaktere (CHR)

**Abhängigkeiten:** RULES (FP-003), ITM, PER.

| ID | Feature und tatsächliches Verhalten | Quelle | Quelle-Status | Bestimmt durch | Ziel | Migration | Legacy-Tests | Akzeptanzkriterium (Ziel) |
|---|---|---|---|---|---|---|---|---|
| FP-030 | **Einheitliches Akteursmodell.** Spieler und NPC sind eine Klasse mit `isNPC`, dazu Registries. | `Player.js` (7,6k LOC), `toJSON` :6520, `fromJSON` :6616 | VERIFIED | D | P0 | PLANNED (Basis S03: Kernmodell `Actor` mit Regelfeldern, `tests/unit/characters/test_actor.py`. Offen B2: alle Felder aus §A.1, Roundtrip gegen Legacy-Fixtures) | `player_entity_fields` | Pydantic-Modell `Actor` mit allen persistierten Feldern aus §A.1. Roundtrip-Test gegen Legacy-Fixtures. |
| FP-031 | **Attribute.** 7 Attribute aus `defs/attributes.yaml`. Der effektive Wert ist Basis + Ausrüstung + Statuseffekte + Ortseffekte. | `Player.js` `getModifiedAttribute`, `getAttributeModifier` | VERIFIED | D | P0 | MIGRATED (S03: `tests/unit/characters/test_actor.py`) | `npc_view_point_totals` | Es gibt **eine** Bonusformel (BUG-02). Unit-Test für jede Modifikatorquelle. |
| FP-032 | **Fertigkeiten.** Globale Skill-Registry (21 Standardskills), fehlende Skill-Metadaten erzeugt die KI. | `Skill.js`, `defs/default_skills.yaml`, `prompts/skills-generator*.xml.njk` | IMPLEMENTED | D/L | P0 | PLANNED (Basis S03: Registry ohne Auto-Registrierung, `tests/unit/characters/test_actor.py`. Offen B4/B5: KI-Vorschlag für neue Skills) | – | Unbekannte Skillnamen aus der KI werden **nicht** automatisch registriert (BUG-06). Neue Skills entstehen nur über einen validierten Vorschlag. |
| FP-033 | **Punktepools.** Freie Attribut- und Skillpunkte werden per Formel berechnet; Skill steigern. | `Player.js` `#evaluatePointPoolState`, `POST /api/player/skills/:skillName/increase` | VERIFIED | D | P0 | MIGRATED (S03: `tests/unit/characters/test_actor.py`) | `npc_levelup_point_allocations`, `npc_view_point_totals` | Die Pools werden bei **allen** Schreibwegen geprüft (Legacy prüft nur `increaseSkill`). |
| FP-034 | **Fähigkeiten.** Rein erzählerisch (Active/Passive/Triggered). Pro Level 3 aus 6 KI-Vorschlägen wählen, Ablehnungen werden gespeichert. | `server.js:19945`, `resolvePlayerAbilitySelectionState`, `GET/POST /api/player/ability-selection*` | PARTIAL | L+D | P1 | PLANNED | `player.declined_abilities`, `player_ability_selection_declined` (grün); `player_abilities_modal_ui` (**rot**, UI) | Eine Einreichung mit falscher Anzahl, Duplikaten oder unbekannten IDs wird atomar abgelehnt (Szenario PROG-5). |
| FP-035 | **XP und Level.** Schwelle 100, Überlauf × 2/3, Skalierung nach Level, Weitergabe an die Party. | `Player.js` `addExperience`, `#scaleExperienceAwardForLevel`, `Events.js:16597` | VERIFIED | D+L | P0 | MIGRATED (S03: `tests/unit/rules/test_progression.py`) | `player.experience_scaling` | XP-Vorschläge der KI sind begrenzt und werden nur **einmal** skaliert (BUG-03). Level-up setzt die Gesundheit gemäß dokumentierter Regel. |
| FP-036 | **Gesundheit.** `maxHP = floor(15 + (Attr/2)*(Level+1))`, passive Regeneration pro Spielminute. | `Player.js` `#calculateBaseHealth`, `applyStatusEffectNeedBarsToAll` | VERIFIED | D | P0 | MIGRATED (S03: `tests/unit/characters/test_actor.py`) | `player.float_health`, `ui.health_drain_indicator` | Unit-Tests für die Formel und die Regeneration über Zeitsprünge. |
| FP-037 | **Tod und Kampfunfähigkeit.** Leichen-Countdown, Party-Mitglieder bleiben erhalten, Inventar wird fallengelassen. | `Player.js` `isDead`-Setter, `finalizeTurn`, `processNpcCorpses` | PARTIAL | D+L | P0 | MIGRATED (S04: `tests/unit/characters/test_inventory_gear_death.py`) | `events.death_incapacitation`, `player.persist_when_dead` (grün); `player.incapacitated_status`, `incapacitate_command` (**rot**) | Kampfunfähig ändert die Gesundheit nicht. `/heal` entfernt den Status „Deceased“ (BUG-11). |
| FP-038 | **Statuseffekte.** Dauer in Minuten (−1 = permanent), Modifikatoren auf Attribute, Skills und Bedürfnisse, Tick pro Minute. | `StatusEffect.js`, `status_effect_list.js` | PARTIAL | D+L | P0 | MIGRATED (S04: `tests/unit/characters/test_effects_and_needs.py`) | `events.status_effect_change`, `thing.multi_status_effect` (grün); `player.status_effect_health_scaling` (**4 rot**) | Ablauf genau beim Ende der Dauer. Änderungen der maximalen Gesundheit durch Effekte folgen einer dokumentierten Regel (Legacy-Fehler nicht übernehmen). |
| FP-039 | **Bedürfnisleisten.** food, stamina, rest, mana. Zeitlicher Abbau, Schwellen mit Prompt-Sätzen, Zielgruppe (Spieler/Party/Nicht-Party), Änderungen nach Größe (klein/mittel/groß). | `defs/need_bars.yaml`, `Player.js` `applyNeedBarChange`, `Events.js` | VERIFIED | D+L | P0 | PLANNED (Basis S04: Leisten, Zielgruppe, Stufen, Schwellen, Ticks in `tests/unit/characters/test_effects_and_needs.py`. Offen: Szenarien NEED-1–8 als Integrationstests mit dem Spielzug, Prompt-Sätze in B4/B5) | `player.need_bar_applicability`, `player.need_bar_audience`, `player.need_bar_prompt_sentences`, `events.need_bar_prompt`, `events.need_bar_tick_order` | Datengetriebene Leisten (YAML). Szenarien NEED-1 bis NEED-8 werden als Backend-Integrationstests nachgebaut. |
| FP-040 | **Dispositionen.** Mehrachsig (platonisch, romantisch, Vertrauen …), Bereich −200..200, Feindseligkeitsschwelle, Ersteindrucks-Multiplikator. | `defs/dispositions.yaml`, `DispositionHostility.js`, `Events.js` `disposition_check` | VERIFIED | D+L | P1 | PLANNED | `player.disposition`, `player.disposition_config`, `disposition_hostility`, `events.hostile_to_friendly` | Änderungen nur in Schritten von `typical_step`, Werte begrenzt. Feindseligkeit wird ausschließlich aus Dispositionen abgeleitet. |
| FP-041 | **Party und Begleiter.** Mitglieder reisen automatisch mit, begleitende NPCs werden validiert. | `PlayerActionCompanions.js`, `GET/POST/DELETE /api/player/party` | VERIFIED | D+L | P1 | PLANNED | `player_action_companions`, `events.party_departure` | Bei Ortswechsel bewegen sich lebende Party-Mitglieder mit, genau einmal (Szenario FAST-4). |
| FP-042 | **Inventar und Währung.** Stapel, Währung ≥ 0, Startinventar per KI. | `Player.js`, `/api/things/:id/give\|drop\|split-stack\|merge-stacks` | VERIFIED | D/L | P0 | PLANNED (Basis S04: atomare Mengenlogik und Property-Test in `tests/unit/characters/test_inventory_gear_death.py`. Offen: Gegenstandsmodelle B2, Startinventar per KI) | `events.transfer_item`, `events.pick_up_item`, `events.drop_item`, `item_currency_conversion` | Item-Transfers sind atomar, und die Gesamtmenge bleibt dabei erhalten (Property-Test). |
| FP-043 | **Ausrüstung.** 13 Slottypen. Der Spieler rüstet selbst aus, NPCs rüsten per KI automatisch aus. | `defs/gear_slots.yaml`, `Player.js` `equipItem`, `POST /api/player/equip`, `prompts/player-equipbest.xml.njk` | VERIFIED | D/L | P0 | PLANNED (Basis S04: Slots und typisierte Fehler in `tests/unit/characters/test_inventory_gear_death.py`. Offen: Auto-Ausrüstung der NPCs per KI, API) | `player_equipment_api`, `thing_equipped_transfer_api` | Ausrüsten in einen ungültigen Slot liefert einen typisierten Fehler (Legacy gibt `true` oder einen String zurück). |
| FP-044 | **NPC-Erinnerungen und Ziele.** Erinnerungen werden bei Ortswechsel bzw. im Party-Intervall erzeugt, die KI wählt die relevanten aus. | `api.js:23788` `runNpcMemoriesPrompt`, `server.js:10149`, `prompts/npc_memory_gen.xml.njk`, `choose_important_memories.njk` | VERIFIED | L | P1 | PLANNED | `api.party_memories_nonblocking`, `server.npc_memory_corpses` | Läuft im Hintergrund. Maximal `max_memories_to_recall` Erinnerungen im Kontext. |
| FP-045 | **Gerichtete Beziehungen** zwischen NPCs (Freitext-Labels). | `base_context_relationships.js`, Tool `setRelationship` | VERIFIED | L | P1 | PLANNED | `player.relationships`, `base_context_relationships`, `chat_tool_relationships` | Der Spieler kann nicht Ziel sein, wie im Legacy-Verhalten. Roundtrip-persistiert. |
| FP-046 | **Fraktionsansehen des Spielers.** Startwerte per KI innerhalb von Grenzen. | `InitialFactionStandings.js`, `PUT /api/player/factions/:id/standing` | PARTIAL | D+L | P1 | PLANNED | `initial_faction_standings`, `events.faction_reputation` (grün); `server.initial_faction_standings` (**rot**) | Startwerte liegen innerhalb von `factions.starting_reputation`. |
| FP-047 | **Charaktererstellung und neues Spiel.** Name, Klasse, Rasse, Level, Attribute und Skills verteilen; Startinventar, Fähigkeiten und Startregion per KI. | `api.js:51311` `POST /api/new-game` (~680 Zeilen), `public/js/new-game.js`, `attribute-skill-allocator.js` | VERIFIED | D+L | P0 | PLANNED | `api.new_game_reset` | Validierte Punktverteilung, einheitliche Grenzen (BUG-07). Der Start ist wiederholbar, ohne dass alte Daten verloren gehen. |
| FP-048 | **Neues-Spiel-Profile** speichern und laden. | `/api/new-game/settings/save\|load\|saves`, `legacy/new-game-settings/` | IMPLEMENTED | D | P1 | PLANNED | – | Profile speichern und laden. Die 5 Legacy-Profile dienen als Vorlage für die mitgelieferten Startprofile (NF-13). |
| FP-049 | **Porträts.** Die KI schreibt den Bildprompt, die Bild-Engine rendert. | `POST /api/players/:id/portrait`, `server.js` `generatePlayerImage` | PARTIAL | L | P2 | PLANNED | `api.entity_image_upload` (grün); `entity_image_prompt` (**rot**) | Siehe IMG. Das Spiel funktioniert ohne Bild-Provider. |
| FP-050 | **NPC-Ansicht und -Bearbeitung** (Inventar, Bedürfnisse, Disposition, Erinnerungen, Ziele). | `GET/PUT /api/npcs/:id` (~490-Zeilen-Handler), `index.njk` NPC-Modals | VERIFIED | D | P2 | PLANNED | `api.npc_edit_mod_fields` | Bearbeitung nur im Spielleitermodus. Felder werden validiert. |
| FP-051 | **Respec** von Skills (nur NPC) und Fähigkeiten, per Slash-Befehl. | `slashcommands/respec_*.js` | VERIFIED | L | P3 | DEFERRED | `server.respec_npc_skills_without_location` | Begründung: Admin-Werkzeug. Kommt mit der Admin-API (FP-162). |
| FP-052 | **Versteckte NPCs und Wahrnehmung.** Automatische vergleichende Proben bei Begegnungen. | `api.js:30252`, `prompts/setting-hide-perception.xml.njk` | VERIFIED | D | P2 | PLANNED | `settings_hide_perception`, `events.hidden_attack_visibility` | Szenarien HIDE-* als Integrationstests. |
| FP-053 | **Tracker.** Plot-Zähler der Typen countdown, numerical_count, x_out_of_total, percentage und short_string. | `Tracker.js`, `/api/trackers*` | VERIFIED | L/D | P1 | PLANNED | `tracker`, `tracker_config`, `chat_tool_trackers`, `events.tracker_updates` | Typvalidierung pro Trackertyp. |
| FP-054 | NPC-Aliase (KI-generiert) für Namensauflösung in Eingaben, z. B. bei Begleitern | `server.js:22173`, `prompts/npc-generate-aliases.xml.njk`, `PlayerActionCompanions.js` | IMPLEMENTED | L/D | P1 | PLANNED | – (Szenario FAST-4) | Alias-Auflösung eindeutig; mehrdeutige Aliase → Rückfrage/Ablehnung statt Raten |

## 3. Welt (WLD)

| ID | Feature und tatsächliches Verhalten | Quelle | Quelle-Status | Bestimmt durch | Ziel | Migration | Legacy-Tests | Akzeptanzkriterium (Ziel) |
|---|---|---|---|---|---|---|---|---|
| FP-060 | **Orte.** Beschreibung, Level, Gefahr, Ausgänge, NPCs, Dinge, Stub-Status, Besuchs- und Favoritenstatus; Generierung per KI. | `Location.js` (2k LOC), `server.js:32022` `generateLocationFromPrompt` | VERIFIED | L/D | P0 | PLANNED (Datenmodell S05: `Location`, `tests/unit/state/test_state.py`; Legacy-Korpus 28/28. Offen: Generierung, Namenssperren, Dedupe) | `location.visited_state`, `location.generation_hints_persistence`, `location.region_membership` | Die Generierung liefert ein validiertes `LocationProposal`. Namenssperrlisten und Dedupe sind getestet. |
| FP-061 | **Regionen.** Hierarchie, Blueprints, Eingang, Gefahrmodifikator, Fraktionskontrolle. | `Region.js` (1,6k LOC), `server.js:35129` | VERIFIED | L/D | P0 | PLANNED (Datenmodell S05: `Region`, Hierarchie zyklenfrei, `test_region_hierarchy_must_not_cycle`. Offen: Blueprints/Generierung, REG-6) | `region.index_cleanup`, `server.region_stub_parsing`, `server.region_arrival_selection` | Roundtrip und Hierarchie-Konsistenz: keine verwaisten Mitgliedschaften (Szenario REG-6). |
| FP-062 | **Stubs und Lazy-Expansion.** Unbesuchte Nachbarn sind Stubs und werden beim Betreten oder im Hintergrund expandiert. | `server.js:13744` `scheduleStubExpansion`, `expandRegionEntryStub`, `/api/stubs/*` | VERIFIED | L | P0 | PLANNED (Datenmodell S05/S07: `StubInfo`, `RegionStub`; Stub darf zu einer noch nicht erzeugten Region gehören. Offen: Expansion) | `utils.pending_region_stubs`, `location_generator_stub_exterior`, `teleport_unstub` | Expansion genau einmal. Bei einem KI-Fehler bleibt der Stub erhalten (Szenario REG-5). |
| FP-063 | **Ausgänge.** Reisezeit, bidirektional, Fahrzeugtyp; manuell anlegen und löschen. | `LocationExit.js`, `POST/DELETE /api/locations/:id/exits*`, `LocationExitSuggestions.js` | PARTIAL | D/L | P0 | PLANNED (Datenmodell S05: Ausgänge einmal gespeichert, Rückrichtung geprüft, `test_bidirectional_exits_need_their_reverse_except_towards_a_stub`. Offen: Anlegen/Löschen) | `api.exit_travel_time`, `api.new_exit_name_validation`, `api.new_exit_summary` (grün); `location_exit_suggestions`, `location_exit.backtrace` (**rot**) | Ausgänge werden nur **einmal** gespeichert (Legacy speichert sie doppelt). Bidirektionale Paare bleiben konsistent. |
| FP-064 | **Bewegung.** Nur über benachbarte Ausgänge; die Zeit schreitet um die Reisezeit fort, Begleiter reisen mit. | `api.js:42066` `POST /api/player/move`, `Events.js:2073` | VERIFIED | D | P0 | PLANNED | `events.move_travel_time`, `events.exit_travel_time`, `api.travel_prose_destination` | Bewegung ohne gültigen Ausgang liefert 422, ohne jede Mutation. |
| FP-065 | **Schnellreise.** Kürzester Pfad (Dijkstra), Vorschau, optionale Reiseprosa. | `Location.js:925` `findShortestTravelRoute`, `GET /api/player/fast-travel-preview` | VERIFIED | D | P1 | PLANNED | `location.shortest_travel_time`, `map_fast_travel_confirmation` | Der Server prüft „besucht“ und die Erreichbarkeit (BUG-08). Die Vorschau ändert nichts (Szenario FAST-1). |
| FP-066 | **Regionskarte und Weltkarte** (Cytoscape) mit Kontextmenü und Ausgängen per Shift-Drag. | `public/js/map.js`, `world-map.js`, `GET /api/map/region`, `/api/map/world` | VERIFIED | D | P1 | PLANNED | `map_region_exit_deletion` | Siehe UI FP-146. |
| FP-067 | **Favoriten, „besucht“, letzter Besuch.** | `PUT /api/locations/:id/favorite` | VERIFIED | D | P1 | PLANNED | `location.favorites`, `ui.location_favorites` | Wird persistiert. |
| FP-068 | **Fahrzeuge.** Ziele, Ankunftszeit, Ein- und Ausstiegssperre während der Fahrt, Ankünfte. | `VehicleInfo.js`, `api.js:18207`, `:18368` `processDueVehicleArrivals` | VERIFIED | D+L | P2 | PLANNED | `vehicle_info.travel_state`, `vehicle_status_command`, `player.current_vehicle` | Ankunft genau einmal (Szenario TIME-5). |
| FP-069 | **Weltzeit und Tagesabschnitte.** Zeit läuft nur vorwärts in ganzen Minuten; Übergänge zwischen Tagesabschnitten und Jahreszeiten. | `Globals.js:978` `advanceTime`, Config `time` | VERIFIED | D (Dauer: L) | P0 | PLANNED (Basis S05: `GameTime{day_index, minute}`, `test_game_time_is_day_index_plus_minute_and_only_moves_forward`. Offen: Tagesabschnitte, TIME-2) | `events.time_passed`, `utils.duration`, `history_time_labels`, `time_command` | Von der KI vorgeschlagene Zeitdauer ist begrenzt. Szenario TIME-2 (Mitternacht) gilt als Test. |
| FP-070 | **Kalender.** Monate, Wochentage, Jahreszeiten, Feiertage; gregorianischer Standard oder per KI erzeugt. | `Globals.js:403`, `/api/calendar`, `/api/settings/calendar/*` | VERIFIED | D/L | P1 | PLANNED (Datenmodell S05: `Calendar` mit Indizes, `test_calendar_references_are_indices_that_must_exist`. Offen: Kalenderrechnung, TIME-3) | `settings_calendar`, `globals.calendar_definition_update` | Szenario TIME-3 (Jahreszeitengrenze). |
| FP-071 | **Wetter.** Pro Region und Jahreszeit gewichtete Zufallswahl, Vererbung von der Elternregion, Exposition pro Ort. | `Region.js:1280` `resolveCurrentWeather`, `LocationWeatherExposure.js` | VERIFIED | D+L | P1 | PLANNED | `location_weather_exposure`, `weather_exposure_scope`, `region.weather_inheritance` | Mit Seed-RNG reproduzierbar. |
| FP-072 | **Geplante Ereignisse.** Die KI legt sie an. Wenn sie fällig sind, werden sie aufgelöst (Spieler anwesend oder abseits), der Tool-Plan wird deterministisch ausgeführt. | `ScheduledEvent.js`, `scheduled_event_runtime.js`, `api.js:9489` | VERIFIED | L/D | P1 | PLANNED | `scheduled_event`, `scheduled_event_runtime`, `scheduled_event_api_integration`, `chat_tool_schedule_event` | Idempotent über Save und Reload (Szenario EVENT-8). |
| FP-073 | **Ortsgefahr und feindliche Ankünfte.** Gefahr 1–5, Ankunftswahrscheinlichkeit mit Halbwertszeit. | `LocationDanger.js`, `LocationHostileArrivalService.js`, `server.js:21160` | VERIFIED | D+L | P2 | PLANNED | `location_danger`, `location_danger_display_config`, `events.danger_level_change`, `api.player_move_hostile_arrival` | Der Ankunftszustand wird persistiert (BUG-10). |
| FP-074 | **Orte und Regionen bearbeiten**, Ort in andere Region verschieben, Mitgliedschaftskonflikte lösen. | `PUT /api/locations/:id`, `/relocate`, `/api/location-region-membership-conflicts*` | IMPLEMENTED | D | P2 | PLANNED | – | Nur im Spielleitermodus, mit Konsistenzprüfung. |
| FP-075 | **Lorebooks im SillyTavern-Format.** Schlüsselwort-Match, Budget von 2000 Token. | `lorebook.js`, `/api/lorebooks*` | IMPLEMENTED | D | P2 | PLANNED | – (keine) | Import der SillyTavern-JSON; Match-Tests (Wortgrenzen als Verbesserung); Budgetgrenze. |
| FP-076 | **Setting bzw. Weltprofil.** Thema, Genre, Ton, Magie- und Techniklevel, Währung, Schreibhinweise, Standardwerte; Felder per KI ausfüllen; klonen, anwenden. | `SettingInfo.js` (1,3k LOC), `/api/settings*` | VERIFIED | D/L | P0 | PLANNED | `settings_hide_perception`, `settings_mod_tabs` | CRUD. Mitgelieferte Startprofile (NF-13). Jedes Weltprofil hat eine Sprache (NF-12). |
| FP-077 | **Regionsgeheimnisse.** Standardmäßig aus. | `Region.js`, Config `regions.secrets_enabled` | VERIFIED | L | P3 | DEFERRED | `region_secrets_config` | Begründung: standardmäßig deaktiviert. Daten werden beim Import erhalten. |
| FP-078 | **Versteckte Gegenstände und Ausgänge.** Plan liegt in `docs/superpowers/plans/2026-09-12-…`. | – | MISSING | – | – | siehe NF-05 | – | – |
| FP-079 | Kurzbeschreibungen für Entitäten (Batch, KI) als kompakter Kontext | `api.js:54168/54192` `/api/short-descriptions/pending\|process`, `prompts/short-description.xml.njk` | VERIFIED | L | P1 | PLANNED | `short_description_prompt` | Fehlende Kurzbeschreibungen werden im Hintergrund nachgezogen (Budget) |

## 4. Gegenstände und Wirtschaft (ITM)

| ID | Feature und tatsächliches Verhalten | Quelle | Quelle-Status | Bestimmt durch | Ziel | Migration | Legacy-Tests | Akzeptanzkriterium (Ziel) |
|---|---|---|---|---|---|---|---|---|
| FP-080 | **Dinge (Items und Szenerie).** Seltenheit, Typdetail, Slot, Attributboni, Statuseffekte, Flags (Behälter, Station, erntbar, zerlegbar, Fahrzeug), Stapel. | `Thing.js` (2,9k LOC), `defs/rarities.yaml`, `server.js:26343` | PARTIAL | L/D | P0 | PLANNED (Datenmodell S05: `Thing`, genau ein Halter pro Ding, `test_every_thing_has_exactly_one_holder`. Offen: Generierung, Seltenheit per RNG) | `thing.container`, `thing.multi_status_effect`, `events.item_ingest` (grün); `item_tooltip_and_description_stats` (**rot**) | Pydantic-Modell `Thing`, Seltenheit per Seed-RNG; die KI-Generierung wird validiert. |
| FP-081 | **Stapel teilen, zusammenführen, kombinieren**; geben, fallenlassen, teleportieren. | `/api/things/:id/separate\|split-stack\|merge-stacks\|give\|drop\|teleport`, `/combine-stacks` | IMPLEMENTED | D | P1 | PLANNED | – | Die Gesamtmenge bleibt erhalten (Property-Test). |
| FP-082 | **Behälter.** Inhalte entstehen beim Öffnen aus Seeds (Multiset-Prüfung). Verschlossene Behälter erfordern eine Probe. | `ContainerContentsGeneration.js:56`, `server.js:16676`, `/api/things/:id/container*` | VERIFIED | L+D | P1 | PLANNED | `api.container_*`, `server.container_contents_parser`, `ui.checked_container_open` | Die generierten Inhalte passen zu den Seeds, sonst wird abgelehnt. |
| FP-083 | **Crafting, Verarbeiten, Zerlegen, Ernten.** Plausibilitätsprüfung, dann Probe (kritische Schwellen fürs Crafting), dann KI-Ergebnis, Zeitfortschritt. | `api.js:42961-44450` `POST /api/craft` (~1490 Zeilen) | VERIFIED | L+D | P1 | PLANNED | `api.crafting_*` (9 Dateien), `item_combiner`, `thing.harvest_history` | Zerlegt in `crafting`-Service mit Unit-Tests pro Modus. Ausgerüstete Items und nicht leere Behälter werden abgelehnt. |
| FP-084 | **Handel und Feilschen.** NPC-Handelsinventar, tägliche Auffrischung, Preise und Feilschen per KI, Abrechnung deterministisch. | `api.js` `validateBarterTransaction`, `applyBarterTransaction`, `/api/npcs/:id/trade/*` | VERIFIED | L+D | P1 | PLANNED | `player.barter_state`, `api.barter_item_reference`, `api.barter_party_members`, `ui.barter_modal_start` | Abrechnung atomar, keine Währung unter 0. Handelssitzungen überleben Save und Reload (BUG-12). |
| FP-085 | **KI-Itemsuche und Item-Kombinierer.** | `POST /api/things/ai-search`, `/ai-combine-candidates` | VERIFIED | L | P3 | DEFERRED | `ai_item_search_ui`, `item_combiner` | Begründung: Komfortfunktion mit zusätzlichen KI-Kosten. |
| FP-086 | **Item in Währung umwandeln.** | `GET/POST /api/things/:id/currency-conversion\|convert-to-currency` | VERIFIED | D | P2 | PLANNED | `item_currency_conversion` | Der Wert wird nach dokumentierter Formel gutgeschrieben. |
| FP-087 | **Atomare Item-Mutation** mit Feldregistry. | `ThingMutationService.js`, `ThingFieldRegistry.js` | PARTIAL | D | P1 | PLANNED (als TI-03) | `thing_mutation_service` (**rot**, Mod fehlt) | Geht im Command-Modell der Domäne auf. |
| FP-089 | Namens-Sperrlisten, Dedupe und Neugenerierung von Floskel-Namen (NPC, Item, Ort/Region) | `defs/banned_*.yaml`, `DuplicateNameUtils.js`, `prompts/{item,npc}-name-regen.xml.njk`, `location_region_name_regen.xml.njk` | VERIFIED | D+L | P1 | PLANNED | `duplicate_name_utils`, `server.location_name_regen_filtering` | Generierte Namen verletzen nie die Sperrlisten; Duplikate werden umbenannt |

## 5. Story, Quests, Fraktionen, Kampf (STY)

| ID | Feature und tatsächliches Verhalten | Quelle | Quelle-Status | Bestimmt durch | Ziel | Migration | Legacy-Tests | Akzeptanzkriterium (Ziel) |
|---|---|---|---|---|---|---|---|---|
| FP-090 | **Quests.** Ziele (optional oder abgeschlossen), Belohnungen (Items, Währung, XP, Ruf, Disposition, Benefits), geheime Notizen, Pause. Angebote müssen bestätigt werden. | `Quest.js`, `QuestConfirmationManager.js`, `QuestRewardBenefitRegistry.js`, `/api/quests*` | VERIFIED | L+D | P0 | PLANNED (Datenmodell S05: `Quest` in `GameState.quests` nach ID (BUG-13 strukturell). Offen: Bestätigung, Belohnungen genau einmal) | `quest.disposition_rewards`, `quest.confirmation_disposition_delta`, `chat_tool_create_quest`, `events.quest_objective_status`, `api.quest_completion_notifications` | Belohnungen werden genau einmal angewendet. Quest-IDs sind eindeutig, auch bei gleichem Namen (BUG-13). |
| FP-091 | **Periodische Quest-Checks** (Intervall 5) und solche, die durch Ereignisse ausgelöst werden. | `Events.runQuestChecks`, Config `quest_checks` | VERIFIED | L | P1 | PLANNED | `quest_check_command` | Intervall konfigurierbar. Ergebnisse werden validiert. |
| FP-092 | **Fraktionen.** Beziehungen, Assets, Rufstufen, Gewaltlevel, Emblem; per KI erzeugt. | `Faction.js`, `/api/factions*`, `prompts/faction-*.xml.njk` | VERIFIED | L/D | P1 | PLANNED (Datenmodell S05: `Faction`. Offen: CRUD, Generierung, REL-4/5) | `chat_tool_upsert_faction_fields`, `faction_emblem_images` | CRUD und Generierung. Szenarien REL-4 und REL-5 gelten als Tests. |
| FP-093 | **Mystery Boxes und Threads.** Offene Erzählfäden mit Grenzen und Aufräumdurchlauf. | `MysteryBox.js`, `MysteryThread.js`, `/api/mystery-*` | VERIFIED | L | P2 | PLANNED | `mystery_box`, `mystery_box_cleanup`, `mystery_thread`, `mystery_threads_config` | Grenzen `max_active` und Boxen pro Thread werden eingehalten. |
| FP-094 | **Story-Tools.** Suche und Ansichten für Szenen, Mysteries und geplante Ereignisse. | `GET /api/story-tools/*`, `index.njk` Story-Tools-Tab | VERIFIED | D | P2 | PLANNED | `story_tools_mystery_boxes_ui` | Read-only-Endpunkte mit Paginierung. |
| FP-095 | **Kampf.** Trefferwurf mit W20 + Angriffsskill + ceil(Level/2) + Attributmodifikator + Umstände gegen DC 10 + Level des Verteidigers + Verteidigungsskill; Schaden nach Ergebnisgrad; Flächenangriffe. | `api.js:21600-21790`, `:22223`, `:22559` | VERIFIED | D+L | P1 | PLANNED (Basis S04: Treffer- und Schadensformeln, Grenzen in `tests/unit/rules/test_combat.py`. Offen: Szenarien COMBAT-1–3, Flächenangriffe im Spielzug) | `chat_tool_resolve_attack`, `chat_tool_resolve_area_attack`, `api.attack_check_parser_retry` | Unit-Tests für Treffer und Schaden. Modifikatoren der KI auf ±10 begrenzt. Szenarien COMBAT-1 bis 3. |
| FP-096 | **NPC-Züge.** Im Kampf standardmäßig an, außerhalb aus. Die KI wählt, welche NPCs handeln. | `api.js:29995-30080`, `:23088`, Config `npc_turns`, `combat_npc_turns` | VERIFIED | L | P1 | PLANNED | `api.combat_npc_turns_config`, `api.combat_turn_scheduling` | Die Config-Schlüssel werden wirklich ausgewertet (BUG-14). Kein NPC handelt doppelt (COMBAT-1). |
| FP-097 | **Kampfstatus `in_combat`.** Wird per KI gesetzt. | `Events.js:12927` | IMPLEMENTED | L | P1 | PLANNED | – | Siehe NF-01 (Initiative). |

## 6. Persistenz (PER)

| ID | Feature und tatsächliches Verhalten | Quelle | Quelle-Status | Bestimmt durch | Ziel | Migration | Legacy-Tests | Akzeptanzkriterium (Ziel) |
|---|---|---|---|---|---|---|---|---|
| FP-100 | **Speichern, Laden, Löschen, Liste.** Ein Verzeichnis pro Spielstand mit 21 JSON- bzw. YAML-Dateien. | `Utils.js:1352` `writeSerializedGameState`, `:1396`, `api.js` `performGameSave`/`performGameLoad` | IMPLEMENTED | D | P0 | MIGRATED (Persistenz S06: `JsonCampaignRepository` create/load/save/list/delete, Roundtrip `test_state_roundtrips_through_the_store_unchanged`, 28 Legacy-Roundtrips, Pfadangriffe `test_path_attacks_are_rejected`. API folgt in B5) | – (Szenarien `*-save-reload`) | Atomares Schreiben (TI-02); Roundtrip-Test aller Modelle; Pfadvalidierung. |
| FP-101 | **Autosave.** Nach Zügen, Crafting und anderen Aktionen; Aufbewahrung von 50. | `api.js:6434-6484` | IMPLEMENTED | D | P0 | PLANNED (Basis S06: Snapshots mit Rotation in den Papierkorb, `test_snapshots_rotate_into_the_trash`. Offen: Autosave-Auslöser nach Zügen, B5) | – | Rotierende Snapshots, und es werden nie mehr als N gelöscht. |
| FP-102 | **Save-Versionierung und Migrationen** (1.1 Bedürfniswerte ×10, 1.2 Zähler-IDs). | `Globals.js:16`, `Utils.js` `#migrateLegacy*` | PARTIAL | D | P0 | MIGRATED (S06/S07: lineare Kette `persistence/migrations.py`, Snapshot vor Migration `test_loading_an_old_format_snapshots_first_and_writes_the_new_format`; Legacy 1.0–1.2 im Test-Loader inkl. Bedürfnis-Skalierung `test_format_1_0_need_bars_are_scaled_like_legacy_did`) | `utils.need_bar_save_version_migration` (grün); `utils.counter_id_migration` (**rot**) | `schema_version` mit linearer Migrationskette. Der Test-Loader (TI-12) liest die Legacy-Formate 1.0 bis 1.2. |
| FP-103 | **Start mit `--load-game`.** | `StartupGameLoad.js` | IMPLEMENTED | D | P3 | DEFERRED | – | Begründung: wird in Docker durch „zuletzt gespielte Kampagne“ ersetzt. |
| FP-104 | **Weltprofile (Settings) persistieren.** | `SettingInfo.save`, `saves/settings/` | IMPLEMENTED | D | P1 | PLANNED | – | Siehe FP-076. |
| FP-105 | **Regel-Overlay pro Spiel** (`gameConfigOverride.yaml`). | `ConfigLoader.js`, `PUT /api/game-config-override` | IMPLEMENTED | D | P2 | PLANNED | – | Ersetzt durch typisierte `CampaignRules`. **Keine** Provider- oder Secret-Felder pro Spielstand (SEC-03). |

## 7. KI-Integration (AI)

| ID | Feature und tatsächliches Verhalten | Quelle | Quelle-Status | Ziel | Migration | Legacy-Tests | Akzeptanzkriterium (Ziel) |
|---|---|---|---|---|---|---|---|
| FP-110 | **OpenAI-kompatibles Chat-Backend** (Endpoint, Key, Modell, Temperaturen, `max_tokens`, `top_p`, Header). | `LLMClient.js:5701` `chatCompletion`, Config `ai` | IMPLEMENTED | P0 | MIGRATED (S08: `app/ai/gateway.py` `LiteLLMGateway`, `tests/unit/ai/test_gateway.py` gegen gemockten HTTP-Transport, `tests/unit/ai/test_providers.py`; echter Provider im Smoke-Test B4 grün: `tests/smoke/test_external_ai.py`, `docs/ai-provider-notes.md`) | – | LiteLLM über die Variable `AI_PROVIDERS` (Architektur §7). |
| FP-111 | **Retry, Timeouts, Wartezeit bei 429/5xx**, Netzwerkfehler. | `LLMClient.js` (`retryAttempts`, `waitAfter*`, `baseTimeoutSeconds`) | VERIFIED | P0 | MIGRATED (S08: Router-Retries mit `AI_MAX_RETRIES`, `Retry-After` → `AIRateLimited.retry_after`, Fallback; je ein Test für Timeout, 429, 5xx, Verbindungsfehler, unbekanntes Modell, leere Antwort, Fallback in `tests/unit/ai/test_gateway.py`) | `llmclient.network_retry_wait` | Begrenzte Retries mit Backoff; kein Retry nach einem Zustands-Commit. Tests mit Fake-Provider für jeden Fehlertyp. |
| FP-112 | **Nebenläufigkeitslimits** pro Modell und global, Vorder- und Hintergrund-Lanes. | `LLMClient.js`, Config `max_concurrent_requests*` | VERIFIED | P1 | MIGRATED (S08/S09: Semaphor pro Provider `test_provider_concurrency_limit_queues_calls`; Hintergrund-Lane weicht dem Vordergrund `ai/budget.py`, `test_background_lane_yields_to_foreground_and_can_be_disabled`) | `llmclient.background_priority` | Semaphore pro Provider; Vordergrund hat Vorrang. |
| FP-113 | **Modell-Overrides pro Prompt** (`ai_model_overrides`). | `LLMClient.js:5004` | VERIFIED | P1 | MIGRATED (S08: `AI_ROUTES` Zweck → Provider, validiert, `null` deaktiviert; `test_route_picks_the_first_provider_and_null_disables_a_purpose`, `test_routes_must_name_a_configured_provider`, `test_fallback_chain_puts_the_routed_provider_first`) | `llmclient.prefill`, `llmclient.sysprompt_append` | `AI_ROUTES`: Zuordnung von Prompt-Zweck zu Provider-Name. |
| FP-114 | **Streaming** mit Start- und Continue-Timeouts. | `LLMClient.js` | PARTIAL | P1 | MIGRATED (S08: `stream_text` mit Start-Timeout = Request-Timeout und gleichem Timeout zwischen Chunks; Abbruch → `AIUnavailable`, Stillstand → `AITimeout`, kein Endergebnis ohne vollständigen Stream; `test_stream_*`. Commit erst nach vollständiger Antwort: Zug-Pipeline B5) | `llmclient.streaming_completion` (**rot**) | Abbruch und Timeout getestet; der Zustand wird erst nach vollständiger Antwort committet. |
| FP-115 | **Validierung der KI-Ausgaben.** XML-Validierung, `xml-fix`-Reparatur, Parse-Retry mit Fehlerfeedback. | `LLMClient.js`, `PromptRetryPolicy.js`, `prompts/xml-fix.xml.njk` | VERIFIED | P0 | MIGRATED (S09: `complete_structured`/`run_structured` – Schema im Prompt, `response_format` nur bei bestätigter Unterstützung, toleranter JSON-Extraktor, strikte Pydantic-Validierung, ein Reparatur-Retry mit Fehlerliste, dann `AIInvalidOutput`/`AIEmptyResponse`; `tests/unit/ai/test_structured.py`, `test_response_format_only_when_litellm_confirms_support`; Prompt-Snapshots `test_prompts.py`) | `prompt_retry_policy`, `events.xml_event_prompt_retry` | JSON und Pydantic statt XML; ein Reparatur-Retry mit Fehlermeldung, danach ein kontrollierter Fehler. |
| FP-116 | **Prompt- und Fehlerprotokolle** in `logs/`, rotiert. | `LLMClient.logPrompt`, `server.js:717` | IMPLEMENTED | P1 | MIGRATED (S09: Metadaten-Zeile `ai_call` ohne Prompttext `test_each_call_logs_metadata_but_no_prompt_text`; Volltext nur mit Debug-Verzeichnis, eine JSONL-Datei pro UTC-Tag, redigiert, `test_full_prompts_go_to_the_debug_dir_only_when_enabled`) | – | Strukturierte Logs ohne Secrets. Volltext-Prompts nur, wenn `AI_DEBUG_LOG_PROMPTS=true`, in ein Volume. |
| FP-117 | **Completion-Kassette** (Record/Replay, SHA-256-Fingerprints). | `LLMCompletionCassette.js` | VERIFIED | P1 | MIGRATED (S08/S09: `FakeGateway` mit Skript pro Zweck, Skriptdatei, `assert_consumed`, strukturierte Antworten und Budget; `tests/unit/ai/test_fake.py`. Recorder für Smoke-Läufe nicht gebaut, optional) | `llmclient.completion_cassette`, `llmclient.force-output` | Ein Fake-Provider mit Skript-Antworten ist die Basis aller Offline-Tests. Optionaler Recorder für Smoke-Läufe. |
| FP-118 | **Multimodal/Vision.** Bild-Upload („Take me there“) zur Erstellung von Setting, Ort und NPC. | Config `ai_multimodal`, `llmclient.vision_routing` | VERIFIED | P3 | DEFERRED | `llmclient.vision_routing` | Begründung: Vision-Fähigkeit des Testmodells unbestätigt (A-04). |
| FP-119 | **Prefill, `sysprompt_append`, Reasoning-Effort.** | `LLMClient.js` | PARTIAL | P2 | MIGRATED (S08/S09: `prefill` und `system_prompt_append` pro Provider, weitere Optionen über `extra` mit `drop_params`; nicht unterstützte Optionen werden einmal pro Provider protokolliert; `test_prefill_and_system_prompt_append`, `test_options_a_model_does_not_take_are_logged_once`) | `llmclient.prefill` (grün); `llmclient.reasoning_effort` (**rot**) | Als optionale Felder pro Route; ohne Unterstützung durch den Provider werden sie ignoriert und protokolliert. |
| FP-120 | **CLI-Bridges** für Codex, Cline und Kimi (lokale Prozesse). | `CodexBridgeClient.js`, `ClineBridgeClient.js`, `KimiBridgeClient.js` | IMPLEMENTED | – | **EXCLUDED** | `llmclient.codex_bridge` u. a. | Begründung: keine API-Provider, sondern lokale Prozesse. Sicherheitsrisiko (SEC-01). Widerspricht dem Verbot, lokale Prozesse zu verwalten. |
| FP-121 | **Lokale Modellverwaltung.** llama.cpp-Router, lokaler Serverprozess, Slot-Cache, Entladen während der Bildgenerierung. | `LlamaCppRouterClient.js`, `LocalLlamaServerProcess.js`, `ImageGenerationModelLifecycle.js` | VERIFIED | – | **EXCLUDED** | `llama_cpp_router_client`, `local_llama_*` | Begründung (E-02, entschieden 2026-10-11): Die App startet und verwaltet keine Prozesse (Sicherheit, Container-Grenzen). Selbstgehostete Server (llama.cpp-Server, Ollama, vLLM, LM Studio …) werden **voll unterstützt**, aber als separat laufender HTTP-Provider über LiteLLM. |
| FP-122 | **TinyBrain.** Gestufte Prompt-Programme für kleine Modelle, 16 Familien. | `TinyBrainPrompt*.js`, `*.tinybrain.njk` | VERIFIED | P3 | DEFERRED | `tiny_brain_prompt_*` | Begründung: Strategie für kleine Modelle mit 25–50 Aufrufen pro Zug. Seit E-02 (selbstgehostete Provider erlaubt) wieder relevant: Nach B4 und B6 wird anhand gemessener Ergebnisse kleiner Modelle neu entschieden. |
| FP-123 | **LiveDeslop** (Logprob-Rewind). | `LiveDeslop.js` | VERIFIED | P3 | DEFERRED | `live_deslop` | Begründung: braucht `top_logprobs` und Assistant-Prefill. Seit E-02 mit selbstgehosteten Providern möglich, aber nicht providerübergreifend. Nur als optionaler Pfad für Provider mit nachgewiesener Logprob-Unterstützung. |
| FP-124 | **OAuth-Refresh-Token-Authentifizierung** am Provider. | `LLMClient.js:7917` | IMPLEMENTED | P3 | DEFERRED | – | Begründung: OpenRouter nutzt API-Keys. Bei Bedarf über LiteLLM nachrüsten. |
| FP-125 | **Prompt-Statistiken** (Ausgabezeichen). | `/promptstats`, `logs/prompt-output-character-stats.json` | IMPLEMENTED | P2 | MIGRATED (S09: Tokens, Kosten, Latenz, Versuche je Aufruf in `ai_call`; `test_each_call_logs_metadata_but_no_prompt_text`) | – | Ersetzt durch Token- und Kosten-Metadaten je Aufruf (TI-09). |

## 8. Bilder (IMG)

| ID | Feature und tatsächliches Verhalten | Quelle | Quelle-Status | Ziel | Migration | Legacy-Tests | Akzeptanzkriterium (Ziel) |
|---|---|---|---|---|---|---|---|
| FP-130 | **Bildgenerierung** für Porträts, Orte, Ausgänge, Items und Fraktionsembleme. Die KI schreibt den Bildprompt. Engines: nanogpt, openai, comfyui. | `server.js` `generate*Image`, `NanoGPTImageClient.js`, `OpenAIImageClient.js`, `ComfyUIClient.js` | PARTIAL | P2 | PLANNED | `faction_emblem_images` (grün); `imagegen_workflow_templates`, `standard_image_workflows` (**rot**, Dateien fehlen) | API-basierte Engines über LiteLLM `aimage_generation`. Bilder sind optional; ohne Provider gibt es einen sauberen Leerzustand. ComfyUI siehe FP-134. |
| FP-131 | **Bild-Upload** für Entitäten. | `/api/images/upload` | VERIFIED | P2 | PLANNED | `api.entity_image_upload`, `ui.entity_image_upload` | MIME- und Größenprüfung; Speicherung im Volume. |
| FP-132 | **Bildvarianten** nach Jahreszeit, Wetter und Licht. | `server.js:1803-2161` | IMPLEMENTED | P3 | DEFERRED | – | Begründung: hohe Bildkosten, setzt FP-130 voraus. |
| FP-133 | **Bildjob-Warteschlange und Fortschritt.** | `/api/jobs*`, `image_job_update` | IMPLEMENTED | P2 | PLANNED | – | Jobstatus über SSE oder Polling. |
| FP-134 | **ComfyUI-Workflows und Presets.** | `ComfyUIClient.js`, `imagegen/`, `ImageWorkflowPresetStore.js` | PARTIAL | P3 | DEFERRED | – | Begründung: selbstgehosteter GPU-Dienst, Workflows teilweise nicht im Repository. Entscheidung E-03. |

## 9. Benutzeroberfläche (UI)

Die UI-Features werden auf Backend-Features abgebildet. Akzeptanz: Component- oder E2E-Test mit der genannten ID gegen das echte Backend mit Fake-KI.

| ID | Oberfläche | Quelle | Quelle-Status | Ziel | Migration | Legacy-Tests |
|---|---|---|---|---|---|---|
| FP-140 | **Abenteuer- bzw. Chat-Ansicht.** Verlauf, Eingabe mit Präfixhilfe, Fortschritt, Zugdiff, Aktionsvorschläge, aktuelle Szene (Ort, NPCs, Items). | `views/index.njk` (43,8k Zeilen), `public/js/chat.js` (11,6k) | IMPLEMENTED | P0 | PLANNED | `adventure_resizable_panels` (**rot**), e2e `action-suggestions`, `empty-action-confirm` |
| FP-141 | **Charakterbogen.** Attribute, Skills, Fähigkeiten, Gesundheit, Bedürfnisse, Status, Ausrüstung, Inventar. | `index.njk` Charakter-Tab, `player-stats.js` | VERIFIED | P0 | PLANNED | `player_skills_modal_ui` |
| FP-142 | **Party-Tab.** | `index.njk` | IMPLEMENTED | P1 | PLANNED | – |
| FP-143 | **Quests-Tab**, Questangebot-Dialog, Quest bearbeiten. | `index.njk` | IMPLEMENTED | P0 | PLANNED | – |
| FP-144 | **Fraktionen-Tab.** | `index.njk`, `faction-editor.js` | IMPLEMENTED | P1 | PLANNED | e2e `faction-emblems` |
| FP-145 | **Beziehungsgraph.** | `relationship-graph.js` | VERIFIED | P2 | PLANNED | `relationship_graph_ui` |
| FP-146 | **Regions- und Weltkarte** mit Schnellreise und Ausgängen. | `map.js`, `world-map.js`, `vehicle-overlay.js` | VERIFIED | P1 | PLANNED | `map_fast_travel_confirmation` |
| FP-147 | **Story-Tools-Tab.** | `index.njk` | IMPLEMENTED | P2 | PLANNED | e2e `story-tools-search` |
| FP-148 | **Favoriten-Tab.** | `index.njk` | VERIFIED | P1 | PLANNED | `ui.location_favorites` |
| FP-149 | **Neues Spiel.** | `views/new-game.njk`, `new-game.js` | IMPLEMENTED | P0 | PLANNED | e2e `new-game.smoke` |
| FP-150 | **Weltprofil-Editor** (Assets, Beziehungen, Rufstufen, Kalender). | `views/settings.njk` (4k) | IMPLEMENTED | P1 | PLANNED | e2e `settings.persistence` |
| FP-151 | **Konfigurationsseite.** | `views/config.njk`, `config.js` | IMPLEMENTED | P1 | PLANNED | e2e `config-page-layout` |

Zu FP-151: Die Seite wird **ersetzt** durch „Spielregeln & Darstellung“ (nur nicht-geheime Werte). Provider und Keys gibt es nur noch über die Umgebung (SEC-02, SEC-03).

| ID | Oberfläche | Quelle | Quelle-Status | Ziel | Migration | Legacy-Tests |
|---|---|---|---|---|---|---|
| FP-152 | **Debug-Seite.** | `views/debug.njk` | IMPLEMENTED | P3 | DEFERRED | – |
| FP-153 | **Log-Viewer.** | `LogViewer.js` | IMPLEMENTED | – | **EXCLUDED** | – |
| FP-154 | **Lorebook-Verwaltung.** | `views/lorebooks.njk` | IMPLEMENTED | P2 | PLANNED | – |
| FP-155 | **Inventar-, Crafting-, Handels- und Behälter-Dialoge** (43 Modals insgesamt). | `index.njk` | VERIFIED | P1 | PLANNED | `crafting_ctrl_enter_ui`, `ui.barter_modal_start`, e2e `crafting.empty-submit` |
| FP-156 | **Mobile Navigation und Lightbox.** | `mobile-adventure-nav.js`, `lightbox.js` | IMPLEMENTED | P1 | PLANNED | e2e `mobile-lightbox-actions` |
| FP-157 | **Entity-Tooltips.** | `chat.js` | IMPLEMENTED | P2 | PLANNED | e2e `entity-tooltips` |
| FP-158 | **Abschlusston** nach der Antwort. | Config `chat_completion_sound` | IMPLEMENTED | P3 | PLANNED | – |
| FP-159 | Spieler-Statistikseite | `api.js:36142` `GET /player-stats`, `views/player-stats.njk`, `public/js/player-stats.js` | IMPLEMENTED | P2 | PLANNED | – |

Begründungen zu den Zeilen oben:

- **FP-152:** Wird durch die Diagnose-Ansicht ersetzt (Status von KI, Persistenz und Version).
- **FP-153:** Wird ersetzt durch strukturierte Logs (`docker compose logs`). Der Legacy-Viewer gibt ohne Authentifizierung vollständige Prompt-Protokolle aus (SEC-05).

## 10. Slash-Befehle (CMD)

Insgesamt 56 Befehle in `slashcommands/`.

| ID | Gruppe | Befehle | Ziel | Migration | Begründung |
|---|---|---|---|---|---|
| FP-160 | Framework und `/help` | `SlashCommandRegistry.js`, `help.js` | P2 | PLANNED | Bequeme Eingabe. Der Client ordnet Befehle API-Aufrufen zu. |
| FP-161 | Spiel-Infos | `calendar_info`, `weather`, `vehicle_status`, `world_outline`, `list_npcs`, `locate`, `scheduled`, `plot_analysis` | P2 | PLANNED | Read-only-Endpunkte. |
| FP-162 | Spielleiter-Cheats | `awardxp`, `heal`, `kill`, `incapacitate`, `setlevel`, `needbars`, `refill_needs`, `teleport`, `time`, `import_item`, `set_last_seen`, `respec_*` | P2 | PLANNED | Admin-API, nur im Spielleitermodus. |
| FP-163 | Wartung mit KI | `housekeeping`, `quest_check`, `runplotsummary`, `runplotexpander`, `tonal_scale_evaluation`, `resolve_mystery_threads`, `fill_exit_travel_times`, `generate_missing_skills`, `regen_party_images`, `random`, `game_intro` | P3 | DEFERRED | Außer `game_intro` (FP-027) und `random` (FP-018); deren Fachlogik ist Teil der Parität. |
| FP-164 | Konfiguration und Modell | `get`, `set`, `reload_config`, `model`, `model_override`, `promptstats`, `reload_lorebooks` | – | **EXCLUDED** | `/set` kann Endpoint und Key umbiegen (SEC-02). Ersatz: Umgebungsvariablen und Diagnose-Endpunkt. |
| FP-165 | Datenreparatur und Debug | `fix_exits`, `orphaned_locations`, `exit_backtraces`, `short_description_check`, `slopwords`, `regex_replace`, `clear_*`, `scrub_legacy_debug` | P3 | DEFERRED | Reparaturen werden durch Invarianten und Validierung beim Laden ersetzt. |
| FP-166 | Export | `export_history`, `scene_summary`, `scene_summaries` | P2 | PLANNED | Export als Markdown oder JSON. |
| FP-167 | `/rp` | schaltet Systeme ab (Events, Plausibilität, Zufall, NPC, Plot) | P2 | PLANNED | Als `CampaignRules`-Schalter. |

## 11. Ausgeschlossen: Plugins und Mods (EX)

Die Ausnahme gilt für den **Erweiterungsmechanismus**. Inhalte, die zum Kernspiel gehören, wurden einzeln geprüft.

| ID | Element | Quelle | Entscheidung | Begründung und Abgrenzung |
|---|---|---|---|---|
| EX-01 | **Mod-System.** `ModLoader`, `ModDiscovery`, `ModManager`, `ModExtensionRegistry` (1,6k LOC, über 20 Erweiterungspunkte), Mod-Routen `/api/mods/*`, Seite `/mods`, Pending-Load-/Mod-Mismatch-Flow, `metadata.enabledMods` | `ModLoader.js`, `ModExtensionRegistry.js`, `ModManager.js`, `ModDiscovery.js`, `views/mods.njk` | **EXCLUDED** | Ausdrücklicher Ausschluss durch den Auftrag. Zusätzlich lädt der Mechanismus beliebigen Code per `require`. Die Zielarchitektur bekommt **keine** Plugin-API. |
| EX-02 | **Mod `scene-illustration`.** Szenenbilder und Galerie. | `mods/scene-illustration/` | **EXCLUDED** | Optionale Erweiterung. Kann später als normales Feature (NF-07) eingeplant werden. |
| EX-03 | **Daten-Mods für Bedürfnisse:** `need-bar-hydration`, `-sanity`, `-social`, `party-needs` | `mods/*/defs/need_bars.yaml` | Mod-Mechanik **EXCLUDED**, Inhalte **PLANNED (P2)** | Das Bedürfnissystem ist Kern (FP-039) und datengetrieben. Die vier Overlays sind reine YAML-Daten und werden als optionale Definitionen in `backend/app/defs/optional/` übernommen, zuschaltbar über `CampaignRules.need_bars`. |
| EX-04 | **Mod-Verpackung** von Item-Modulen, Implantaten und Zaubern (`mods/modules`, `mods/implants`, `mods/spells`) | Mods fehlen in dieser Kopie (`mods/*` steht in `.gitignore`). Belegt sind Doku, Spezifikationen, Tests und die Hilfsklassen `modding/ActorAttachmentSystem.js` und `modding/ActorActivatableSystem.js`. | Mod-Verpackung **EXCLUDED**, Inhalte **PLANNED als Kernfunktionen** (FP-180 bis FP-182) | Entscheidung F-02 (2026-10-11): Die Funktionen gehören zum Spiel. Sie werden als normale Domänenmodule gebaut, nicht über eine Plugin-API. |
| EX-05 | **`nsfw-boost`, `need-bar-lust`, `portrait-overlays`, `npc-needs`** | Nur aus Doku und Tests referenziert | **EXCLUDED** | Nicht vorhanden, Mod-Inhalte. |

Weitere ausgeschlossene Infrastruktur, ohne Mod-Bezug:

- FP-120 (CLI-Bridges)
- FP-121 (lokale Modellverwaltung)
- FP-153 (Log-Viewer)
- FP-164 (Konfigurations-Befehle)
- Selbstneustart (`server.allowSelfRestart`, `server.js:15170`)
- `POST /api/test-config` (SEC-01), ersetzt durch `GET /api/v1/ai/health`
- Benchmarks und Hilfsskripte (`scripts/`, `benchmarks/`)

---

## 11a. Ehemalige Mod-Inhalte als Kernfunktionen (Entscheidung F-02)

Die Quelle ist **Dokumentation und Teilcode**, nicht lauffähiger Mod-Code. Der Quellstatus ist deshalb `PARTIAL`. Umgesetzt wird nach den Spezifikationen und als normale Domänenmodule.

| ID | Feature und dokumentiertes Verhalten | Quelle | Quelle-Status | Ziel | Migration | Legacy-Tests | Akzeptanzkriterium (Ziel) |
|---|---|---|---|---|---|---|---|
| FP-180 | **Item-Module (Sockelsystem).** Ausrüstbare Basis-Items haben `moduleSlots` mit Slottypen aus dem Weltprofil (Presets: Module, Crystal, Mod, Materia). Modul-Items mit `moduleType` werden in passende freie Slots eingesetzt. Eingesetzte Module tragen Attributboni und Statuseffekte bei, sobald das Basis-Item ausgerüstet ist. Bei Stapeln wird ein Einzelstück abgespalten. Aufteilen ist gesperrt, solange Module eingesetzt sind. Dazu eine Werkbank-UI. | `legacy/docs/mods/modules.md`, `docs/classes/ItemModuleSystem.md`, `docs/superpowers/specs/2026-05-26-modular-items-design.md` | PARTIAL (Code fehlt) | P1 | PLANNED (Datenmodell S05: `module_slots`, `module_type`, `installed_module_ids`, Slottypen im Weltprofil; Invarianten `test_module_rules`. Offen: Ein-/Ausbau, Boni, Werkbank) | `item_module_system`, `modules_*` (rot, Mod fehlt) | Validierungsregeln aus `modules.md` §„Thing Fields And Validation“ als Unit-Tests. Ein-/Ausbau atomar, auch bei Stapeln. Boni nur bei ausgerüstetem Basis-Item. |
| FP-181 | **Implantate.** Items mit `implantSlot` werden in Körperslots des Akteurs eingesetzt, getrennt von normalen Ausrüstungsslots. Sie bleiben im Inventar und tragen Attributboni und Statuseffekte bei. Verlässt ein Item das Inventar, wird die Zuordnung bereinigt. Das Gesundheitsverhältnis bleibt erhalten. | `legacy/modding/ActorAttachmentSystem.js` (295 Zeilen), `docs/classes/ActorAttachmentSystem.md`, `docs/superpowers/plans/2026-05-23-implants-and-mod-hooks.md` | PARTIAL (Helfer vorhanden, Mod fehlt) | P1 | PLANNED (Datenmodell S05: `Thing.implant_slot`, `Actor.implants`; `test_implants_stay_in_the_inventory_and_fit_their_slot`. Offen: Ein-/Ausbau, Kapazität, Boni) | – | Ein-/Ausbau, Duplikat- und Slotprüfung, Bereinigung bei Inventarverlust, Boni. Die Legacy-Lücke „keine Slot-Kapazität“ wird geschlossen: Die Kapazität pro Slot ist konfigurierbar. |
| FP-182 | **Zauber (aktivierbare Fähigkeiten mit Mana).** Akteure lernen generierte Zauber (Name, Beschreibung, Level, Wirkung, Manaverbrauch low/medium/high). Die Kosten berechnet die Formel `baseCost * level` mit Basiswerten 10/25/50. Ein Wirken verbraucht Mana aus dem Bedürfnis `mana` und schlägt bei zu wenig Mana fehl. | `legacy/modding/ActorActivatableSystem.js` (266 Zeilen), Implantat-/Zauber-Plan (s. o.), `defs/need_bars.yaml` (`mana`) | PARTIAL (Helfer vorhanden, Mod fehlt) | P1 | PLANNED (Datenmodell S05: `Actor.spells`, `Spell`. Offen: Kostenformel, Mana, Lernen) | – | Kostenformel, Manaprüfung und -abzug deterministisch. Die KI darf Zauber nur vorschlagen, das Lernen wird validiert. Die Wirkung läuft über die normalen `ProposedChange`-Typen. Kein Wirken bei zu wenig Mana. |

---

## 12. Technische Verbesserungen (TI)

Diese Einträge sind keine Original-Features.

| ID | Verbesserung | Anlass (belegt) | Ziel | Migration |
|---|---|---|---|---|
| TI-01 | Modulare Domäne statt Gott-Dateien | `api.js` hat 56k LOC und läuft in `with(scope)` mit rund 140 impliziten Abhängigkeiten. Dazu `server.js` 36k, `Events.js` 19k, `Player.js` 7,6k. | P0 | PLANNED (Basis S01: Schichtenverzeichnisse, Import-Regel-Test `tests/unit/test_core.py::test_domain_does_not_import_io_or_frameworks`) |
| TI-02 | Atomares Speichern (temp + fsync + `os.replace`), eine Datei pro Kampagnenzustand | `Utils.js:1352`: 19 parallele `writeFile` ohne Atomarität | P0 | MIGRATED (S06: `persistence/json_store.atomic_write`, `test_a_crash_before_replace_leaves_the_old_file_intact`, eine `state.json` pro Kampagne) |
| TI-03 | KI-Vorschläge werden typisiert, validiert, begrenzt und atomar pro Zug angewendet | Tool-Loop mutiert direkt; unbegrenzte Modifikatoren (`chat_tool_calls.js:9402`); `postProcessingErrors` nach Teilanwendung | P0 | PLANNED |
| TI-04 | Seed-RNG pro Kampagne; jeder Wurf wird protokolliert | `nunjucks_dice.js` nutzt `Math.random`; der vorhandene Seed wird nie genutzt | P0 | PLANNED (Basis S02: `Rng` in `app/domain/rules/dice.py`, `tests/unit/rules/test_dice.py`. Offen: Wurfprotokoll im Zug, B5) |
| TI-05 | Secrets nur aus der Umgebung; nie in API, UI, Logs oder Spielständen | `views/config.njk:213` rendert den API-Key | P0 | PLANNED (Basis S08: Kanarien-Key weder in Fehlern noch Logs noch `/ai/health` – `test_canary_key_is_not_in_errors_or_logs`, `test_ai_health_lists_names_models_and_routes_but_no_secrets`; keine Env-Keys für keyless Provider; LiteLLM-Logs laufen durch die Redaktion. Offen: UI, Spielstände) |
| TI-06 | Sichere Standardkonfiguration: Bindung an `127.0.0.1`, Origin-Prüfung, keine Prozessausführung, kein SSRF über Konfiguration | SEC-01 bis SEC-06 | P0 | PLANNED (Basis S01: Bind `127.0.0.1` per uvicorn-Default, Origin-Prüfung für Mutationen, keine Prozessausführung; `tests/api/test_app.py`. Offen: Origin-Prüfung für SSE in B5) |
| TI-07 | OpenAPI-Vertrag; TS-Typen werden daraus generiert | Bisher keine formalen Verträge | P0 | PLANNED |
| TI-08 | Korrektur belegter Regelfehler | BUG-01 bis BUG-14 | P0/P1 | PLANNED (B1: BUG-01 bis BUG-07 behoben, BUG-11 auf Domänenebene; Regressionstests in `tests/unit/`) |
| TI-09 | Strukturierte Logs mit Request- und Turn-ID; KI-Aufrufprotokoll mit Tokens, Kosten und Latenz (redigiert) | Bisher Textlogs mit Volltext | P1 | MIGRATED (B0: JSON-Logs mit `request_id`; S09: KI-Aufrufprotokoll `ai_call` mit `purpose`, `turn_id`, Provider, Modell, Tokens, Kosten, Latenz, Versuchen, Ergebnis; `test_each_call_logs_metadata_but_no_prompt_text`) |
| TI-10 | Kostenkontrolle: Aufrufbudget pro Zug, Hintergrundprompts abschaltbar, Rate-Limit-Schutz | Legacy: 4–7 Aufrufe pro Zug plus Hintergrund; TinyBrain 25–50 | P0 | MIGRATED (S09: `ai/budget.py` – Aufrufe pro Zug inkl. Reparatur-Retries, Hintergrund abschaltbar und nur ohne laufenden Vordergrundaufruf, Rate-Limit-Schutz über Router-Retries und `Retry-After`; `tests/unit/ai/test_budget.py`, `test_gateway_enforces_the_budget_before_calling`. Aufruf von `end_turn` in der Zug-Pipeline B5) |
| TI-11 | Ein Schreiber pro Kampagne (Lock), idempotente Zug-IDs | Bisher globaler In-Memory-Zustand | P0 | PLANNED (Basis S06: optimistische Sperre `expected_version`, `test_save_rejects_a_stale_version`. Offen: Lock pro Kampagne und idempotente Zug-IDs, B5) |
| TI-12 | Legacy-Spielstände (Format 1.0–1.2) als **Testkorpus**: Ein Loader nur für Tests validiert das neue Datenmodell gegen 28 realistische Spielstände. Ein produktiver Import ist zurückgestellt, weil laut F-01 keine Nutzer-Spielstände existieren. | 27 Fixtures unter `tests/followup_api_playtest/fixtures/*/save` plus `tests/e2e/fixtures/playthrough_save_start` | P0 (Testkorpus) / DEFERRED (Produktimport) | MIGRATED (S07: `tests/legacy_fixtures/`, 28/28 geladen, Zahlen = `metadata.json`, Quell-Hashes unverändert, Store-Roundtrip; Produktimport bleibt DEFERRED) |
| TI-13 | Tests ohne Quelltext-Ausschnitte (Verhalten statt `indexOf`-Slices) | Legacy-Tests brechen bei Refactoring | P0 | PLANNED (gilt laufend; S01-Tests prüfen nur Verhalten bzw. AST, keine Quelltext-Slices) |
| TI-14 | Lazy-Weltgenerierung im Hintergrund mit Fortschritt und Wiederaufnahme | Generierung einer neuen Region ist laut README „takes a long time“ | P1 | PLANNED |
| TI-15 | **Sprachneutrale strukturierte Daten.** KI-Ausgaben, die der Code auswertet, enthalten nie sprachabhängige Formate. Zahlen sind JSON-Zahlen, Dauern ganzzahlige Minuten, Spielzeit `{day_index, minute}`, echte Zeitpunkte ISO 8601 UTC, Kategorien englische Enum-Schlüssel. Nur Erzähltexte, Namen und Beschreibungen sind in der Kampagnensprache. | Legacy parst englische Freitext-Formate, z. B. Dauern und Uhrzeiten wie „until 5pm“ in `Utils.js` und `TinyBrainPromptParsers.js` (laut `docs/classes/Utils.md`); das bricht in anderen Sprachen | P0 | PLANNED (Basis S05: `GameTime`, Kalenderindizes, typisierte Tracker, BCP-47-Sprache, strenges Lesen gespeicherter Daten `test_stored_state_is_read_strictly_so_localized_numbers_never_slip_in`. S09: KI-Ausgaben werden strikt validiert, Schemaanweisung im Prompt; `Intent` lehnt lokalisierte Werte ab `test_intent_rejects_localized_values`, Datums- und Zeittexte `test_date_text_is_rejected_through_the_repair_path`. Offen: Test pro `ProposedChange`-Schema in S11) |
## 13. Neue Produktfunktionen (NF)

Diese Funktionen sind **nicht** Teil der Original-Parität. Sie werden erst nach dem Paritäts-Release umgesetzt, sofern nicht anders freigegeben.

| ID | Funktion | Begründung (Prüfliste aus dem Auftrag) | Status |
|---|---|---|---|
| NF-01 | Initiative und explizite Kampfrunden | Fehlt; die KI entscheidet Kampfbeginn und Reihenfolge (FP-096/097) | PLANNED (nach Parität) |
| NF-02 | Undo des letzten Zuges über Snapshots | Idee in `docs/ideas/delta_undo_implementation_plan.md`, nicht implementiert | PLANNED (billig dank TI-02) |
| NF-03 | Spieler-Journal und Chronik (aus Szenenzusammenfassungen, Quests, Entdeckungen) | Nur teilweise vorhanden (Story-Tools, Export) | PLANNED |
| NF-04 | Mechanische Fähigkeiten (Kosten, Wirkung) | Fähigkeiten sind rein narrativ (FP-034). Zauber (FP-182) decken den Kern ab; allgemeine Fähigkeitsmechanik wird danach entschieden. | offen |
| NF-05 | Versteckte Gegenstände und Ausgänge mit Entdeckungsprobe | Plan vorhanden, Code fehlt (FP-078) | PLANNED |
| NF-06 | Kampagnenübersicht (mehrere Kampagnen, zuletzt gespielt, Snapshots) | Bisher Save-Ordner ohne Kampagnenbegriff | P0 (Teil der neuen Persistenz); Basis S06: `list_campaigns` sortiert nach „zuletzt gespielt“, Snapshots pro Kampagne (`test_campaign_list_is_sorted_by_last_played_and_filtered_by_owner`). Offen: API und UI |
| NF-07 | Szenenillustration als Kernfeature | Ersetzt EX-02 bei Bedarf | offen |
| NF-08 | Benutzerkonten und Authentifizierung | Laut Auftrag nur vorbereitet | vorbereitet, nicht implementiert |
| NF-12 | **Mehrsprachigkeit.** UI auf Englisch (Standard) und Deutsch über i18n. Erzählung in beliebiger Kampagnensprache (BCP-47-Code pro Kampagne). Sprachspezifische Listen (Slopwords, verbotene Namen) gibt es pro Sprache. | Entscheidung F-04 (2026-10-11); Legacy ist nur Englisch | P0 (Grundlagen: TI-15, i18n-Gerüst, Sprachfeld), P1 (deutsche Übersetzung, Listen pro Sprache) |
| NF-14 | **Lebendige Welt (NPC-Simulation).** NPCs haben Tagesabläufe (Aufenthaltsort je Tageszeit und Jahreszeit), bewegen sich deterministisch über Ausgänge mit Reisezeit und verfolgen eigene Ziele. Wichtige NPCs handeln abseits der Szene, über dieselben validierten Vorschläge wie der Spieler und mit KI-Budget. Ihre Handlungen haben Konsequenzen für Quests, Fraktionen, Handel und Orte. Für den Spieler sichtbar als Gerüchte, Neuigkeiten und „während du weg warst“. | Wunsch des Nutzers (2026-10-11): „NPCs agieren in der Welt wie ich“. Legacy hat nur ein schwaches Gegenstück: Zweimal pro Spieltag wählt die KI 5 abwesende NPCs, schreibt eine Kurznotiz und optional einen neuen Ort (`legacy/prompts/_includes/offscreen-npc-activity-daily.njk`, FP-029). Es gibt keine Tagesabläufe und keine regelbasierte Bewegung. | PLANNED (S40–S42, nach den großen Systemen) |
| NF-13 | **Mitgelieferte Startinhalte.** 2–3 Weltprofile und Neues-Spiel-Vorlagen, abgeleitet aus Legacy-Defaults (`defs/`, Gregorianischer Kalender, `new-game-settings/`) und verbessert. Dazu eine deterministische Demo-Kampagne als Test- und Entwicklungsfixture. | Entscheidung F-01: keine Nutzer-Spielstände vorhanden | P1 |

## 14. Belegte Legacy-Fehler, die nicht übernommen werden

| ID | Fehler | Beleg |
|---|---|---|
| BUG-01 | DC „hard“ liegt unter „medium“: auf Level 1 ist hard 11, medium 16 | `config.default.yaml` `formulas.dc.hard: "floor(10 + level * 1.2)"` — **behoben S02**: `test_regression_hard_is_never_below_medium`, `test_regression_misordered_dc_config_is_rejected` |
| BUG-02 | Zwei Attributbonus-Formeln (`floor((v-10)/2)` und `floor(v/2)`); `modifierFormula` wird ignoriert | `Player.js` `getAttributeModifier` / `getAttributeBonus` / `#calculateAttributeModifier` — **behoben S03**: `test_regression_one_attribute_bonus_formula`, `test_regression_checks_use_the_same_formula_and_it_is_configurable` |
| BUG-03 | XP wird doppelt skaliert (in Events und in `addExperience`); KI-XP ohne Obergrenze | `Events.js:16597`, `Player.js` — **behoben S03**: `test_regression_xp_is_scaled_exactly_once`, `test_regression_gameplay_xp_is_capped` |
| BUG-04 | Unbekanntes Schwierigkeitslabel ergibt `dc=null` und damit einen Erfolg ohne Wurf | `server.js:11299` — **behoben S02**: `test_regression_unknown_difficulty_is_an_error_not_a_free_success` |
| BUG-05 | Würfel-Override `<N>` ohne Grenze; Umstandsmodifikatoren bei Proben unbegrenzt | `api.js:936`, `chat_tool_calls.js:9402` — **behoben S02** (Domänenregel): `test_regression_die_override_is_bounded`, `test_regression_circumstance_modifiers_are_bounded`. Die GM-/Debug-Freigabe für `<N>` folgt mit FP-005 |
| BUG-06 | Unbekannte Skillnamen aus KI-Ausgaben werden global registriert | `server.js:11180` `resolvePlayerSkillValue` — **behoben S03**: `test_regression_unknown_skill_is_not_registered_and_counts_as_missing` |
| BUG-07 | Widersprüchliche Attributgrenzen (3–18, 1–20, keine); `setLevel` hat eine Obergrenze von 20, `levelUp` keine | `api.js` `create-from-stats`, `Player.js` — **behoben S03** (Domänenregel): `test_regression_uniform_attribute_skill_and_level_bounds`, `test_regression_xp_never_levels_beyond_the_level_cap`. Die Erstellung selbst folgt mit FP-047 |
| BUG-08 | Schnellreise wird nur im Client geprüft; ohne Route ist die Reisezeit 0 | `map.js:629`, `api.js:54654` |
| BUG-09 | Eine Region ohne Seeds blockiert auch die globalen Zufallsereignisse | `api.js` ca. Zeile 20677 |
| BUG-10 | Zustand feindlicher Ankünfte wird vermutlich nicht gespeichert (VERMUTET) | `server.js:20893` gegenüber `api.js:52406-52440` |
| BUG-11 | `/heal` entfernt den Status „Deceased“ nicht (VERMUTET) | `slashcommands/heal.js` — **behoben S04 (Domäne)**: `revive` setzt Tod, Kampfunfähigkeit und Countdown zurück (`test_the_dead_do_not_regenerate_and_revive_clears_everything`); der Slash-Befehl folgt mit CMD |
| BUG-12 | Handelssitzungen werden nicht persistiert | `api.js` `barterSessions` (In-Memory-Map) |
| BUG-13 | Quests mit gleichem Namen überschreiben einander im Index | `Quest.js` `#indexByName` |
| BUG-14 | `combat_npc_turns.maxNpcsToAct` in der YAML wird ignoriert; der Code liest `max{Friendly,Hostile}NpcsToAct`, daher gilt für Feinde das Limit 0 | `api.js:23020`, `docs/config.md:1411` |
| BUG-15 | Die Legacy-Testsuite hat 55 rote Tests (siehe §0.3), darunter echte Logikfehler bei Statuseffekten und der ID-Migration | Testlauf 2026-10-11 |

## 15. Anhang: Persistierte Legacy-Datenmodelle

Grundlage für den Test-Loader (TI-12) und das neue Datenmodell.

- **A.1 Actor** (`Player.toJSON`, `Player.js:6520`): Identität (id, name, aliases, description, class, race, gender, factionId, isNPC, hiddenFromPlayer); Werte (level, experience, health, attributes, skills, abilities, declinedAbilities, pendingAbilityOptionsByLevel); statusEffects, needBars (+applicability, ratesAppliedAt); Lebenszustand (isDead, inCombat, persistWhenDead, corpseCountdown); inventory (IDs), gear, currency, Handel (barterInventory, willingToTrade, tradeRefusalExpiresAt, barterProfile); Party (partyMembers, partyMemoryHistorySegments …); Soziales (dispositions, factionStandings, relationships, importantMemories); personality (goals, characterArc, aiNotes …), playerGuidance; Ort (currentLocation, previousLocationId, last_seen_*); quests (verschachtelt); imageId; modState (wird beim Import verworfen und protokolliert).
- **A.2 Location, Region, Exit, Thing, Quest, Faction:** siehe `docs/api/serialization.md` im Altprojekt. Die vollständige Abbildung auf das neue Modell und alle Abweichungen stehen in [data-model.md](data-model.md) (B2).
- **A.3 Spielstand-Dateien** (Legacy 1.2): `gameWorld.json`, `chatHistory.json`, `chatSummaries.json`, `sceneSummaries.json`, `images.json`, `things.json`, `allPlayers.json`, `factions.json`, `skills.json`, `trackers.json`, `mysteryBoxes.json`, `mysteryThreads.json`, `scheduledEvents.json`, `pendingRegionStubs.json`, `pendingQuestConfirmations.json`, `worldTime.json`, `calendarDefinition.json`, `metadata.json`, `setting.json` (optional), `gameConfigOverride.yaml`.
