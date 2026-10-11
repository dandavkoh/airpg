# Spielregeln (Domäne)

> Verbindliche Beschreibung aller Formeln in `backend/app/domain/rules` und `backend/app/domain/characters`.
> Jede Abweichung vom Altprojekt ist markiert: **Abweichung** (bewusste Korrektur, mit BUG-ID) oder **Entscheidung** (Legacy-Verhalten war unklar).
> Quellen im Altprojekt stehen jeweils dabei. Alle Formeln sind konfigurierbar; die Werte hier sind die Defaults.

## 1. Zufall (TI-04, ADR-13)

- `Rng` ist SplitMix64. Der gesamte Zustand ist **eine** Ganzzahl (`state`), wird mit der Kampagne gespeichert und liefert nach dem Laden exakt dieselbe Folge.
- `randint(a, b)` nutzt Rejection Sampling, also keine Modulo-Verzerrung.
- Die Domäne importiert kein `random`; jeder Wurf bekommt den RNG übergeben.
- **Abweichung:** Legacy (`nunjucks_dice.js`) nutzte `Math.random`, ein Seed wurde nie verwendet.

## 2. Würfelnotation

`[N]dS[kh|kl|dh|dl K][±M]`, z. B. `1d20`, `4d6dl1`, `2d8+3`. Grenzen: 1–100 Würfel, 1–1000 Seiten. Das Ergebnis (`DiceRoll`) enthält alle Würfe, die behaltenen Würfe, den Modifikator und die Summe und kann so ins Zugprotokoll.

**Entscheidung:** Reroll (`r`), explodierende Würfel (`!`) und `adv`/`dis` aus `nunjucks_dice.js` sind nicht übernommen. Kein Kernpfad nutzt sie; `adv` entspricht `2d20kh1`.

## 3. Formeln

Quelle: `public/js/formula-evaluator.js`. Formeln werden mit `ast` geparst und über eine Whitelist ausgewertet, **nie** mit `eval`.

- Zahlen, `+ - * /`, `^` als Potenz (rechtsassoziativ), unäres Minus, Klammern.
- Variablen; Punktnamen wie `attribute.strength.value` laufen durch verschachtelte Mappings.
- `infinity` = `1e100` (wie Legacy).
- Funktionen: `abs`, `round` (JS-Semantik: .5 rundet nach oben), `floor`, `ceil`, `min`, `max`, `clamp(x, lo, hi)`.
- Jeder Fehler (unbekannte Variable, Division durch null, Überlauf, nicht endliches Ergebnis) ist ein `FormulaError`. Maximale Länge: 500 Zeichen.
- **Abweichung (Randfall):** `-2^2` ergibt −4 (übliche Mathematik); Legacy band das unäre Minus stärker (4). Keine Default-Formel ist betroffen.

## 4. Proben (FP-003)

```
Gesamt = W20 + Skill + Attributbonus × (2, falls der Skill fehlt) + Umstände
Margin = Gesamt − DC
```

Quelle: `server.js:11299` `resolveActionOutcome`.

### 4.1 Schwierigkeit und DC

Der DC hängt vom Ortslevel (`level`) ab. Defaults:

| Schwierigkeit | Formel | Level 1 | Level 10 |
|---|---|---|---|
| trivial | `0` | 0 | 0 |
| easy | `10 + level` | 11 | 20 |
| medium | `floor(15 + level * 1.1)` | 16 | 26 |
| hard | `floor(20 + level * 1.2)` | 21 | 32 |
| very_hard | `floor(25 + level * 1.3)` | 26 | 38 |
| legendary | `floor(30 + level * 1.4)` | 31 | 44 |

- **Abweichung BUG-01:** Legacy-Config hatte `hard = floor(10 + level * 1.2)`, also auf Level 1 hard 11 < medium 16. Korrigiert auf den Code-Default `20` (`utils/dc-formulas.js`). Beim Laden der Regeln wird für Level 1–20 geprüft, dass der DC mit der Schwierigkeit nicht sinkt; sonst ist die Konfiguration ungültig.
- **Entscheidung:** DC = `ceil(Formelwert)`. Bei ganzzahligen Gesamtwerten und Margin-Schwellen ist das exakt gleichwertig zum Legacy-Vergleich mit dem rohen Wert.
- **Abweichung BUG-04:** Ein unbekanntes Schwierigkeitslabel ist ein Fehler (`unknown_difficulty`). Legacy lieferte `dc = null` und damit einen Erfolg ohne Wurf. Labels werden wie in Legacy normalisiert (`"Very Hard"` → `very_hard`).

### 4.2 Ergebnisgrade

Margin-Schwellen (Formeln mit `level`; Legacy-Config):

| Grad | Bedingung |
|---|---|
| critical_success | Margin ≥ 20 **und** W20 ≥ kritische Erfolgsschwelle, sonst major_success |
| major_success | Margin ≥ 10 |
| success | Margin ≥ 3 |
| barely_succeeded | Margin ≥ 0 |
| critical_failure | Margin ≤ −20 **und** W20 ≤ kritische Fehlschlagsschwelle, sonst major_failure |
| major_failure | Margin ≤ −10 |
| failure | Margin ≤ −3 |
| barely_failed | sonst |

- Kritische Schwellen (inklusiv): `normal` 16/4, `crafting` 19/2.
- Reihenfolge der Margins wird für Level 1–20 geprüft: `critical_success ≥ major_success ≥ success ≥ barely_succeeded > failure ≥ major_failure ≥ critical_failure`.
- Bei Schwierigkeit `trivial` ist das Ergebnis mindestens `success`.
- Plausibilität `trivial` → `automatic_success`, `implausible` → `implausible_failure`, jeweils ohne Wurf.

### 4.3 Umstände und Würfel-Override

- **Abweichung BUG-05:** Umstandsmodifikatoren pro Eintrag höchstens ±5, Summe höchstens ±10 (Architektur §7.4), sonst `circumstance_out_of_range`. Ein vorgegebener Würfelwert muss 1–20 sein, sonst `die_out_of_range`. Legacy begrenzte beides nicht.

## 5. Vergleichende Probe (FP-004)

Quelle: `chat_tool_calls.js:2166`, `server.js` `resolveActionOutcome` (Zweig `opposedCheck`).

- Beide Seiten würfeln W20 (zuerst der Handelnde) und addieren Skill und Attributbonus (doppelt ohne Skill). Umstände gelten nur für den Handelnden.
- Margin = eigenes Gesamt − Gesamt des Gegners; Einteilung wie in §4.2 (Modus `normal`).
- **Gleichstand gewinnt der Handelnde** (Margin 0 = `barely_succeeded`), wie in Legacy.
- Dass Handelnder und Gegner verschieden sind, prüft der Aufrufer (Akteursauflösung, B5).

## 6. Akteur, Attribute und Skills (FP-030 bis FP-032)

Quelle: `Player.js` (`getModifiedAttribute`, `#calculateAttributeModifier`, `getAttributeBonus`), `Skill.js`, `defs/attributes.yaml`, `defs/default_skills.yaml`.

- Spieler und NPC sind ein Modell (`Actor`, `is_npc`). Ein neuer Akteur hat alle 7 Attribute auf ihrem Default (10), jeden registrierten Skill auf 1 und volle Gesundheit. In B1 enthält `Actor` nur die regelrelevanten Felder; die übrigen persistierten Felder (Paritätsdokument §15 A.1) folgen in B2.
- **Effektiver Wert** = Basis + Summe aller Modifikatoren für dieses Ziel. Quellen wie in Legacy: Ausrüstung, Statuseffekte, Ortseffekte, Equipper-Effekte von Gegenständen.
- **Attributbonus:** `floor((value - 10) / 2)`, konfigurierbar als `attribute_modifier`.
  - **Abweichung BUG-02:** Legacy hatte zwei Formeln: Proben nutzten `floor(value / 2)`, Kampf und Punktepools `floor((value - 10) / 2)`; die konfigurierte `modifierFormula` wurde ignoriert. Jetzt gibt es **eine** Formel für Proben, Kampf und Pools. **Folge für das Spielgefühl:** Bei Attribut 10 gibt es in Proben +0 statt +5; Proben werden also schwerer. Wer das Legacy-Gefühl will, setzt `attribute_modifier: "floor(value / 2)"` (gilt dann überall). Entschieden vom Nutzer am 2026-10-11.
- **Skill-IDs** sind Slugs der Namen (`"Sleight of Hand"` → `sleight-of-hand`). Die Suche geht ohne Groß-/Kleinschreibung über ID oder Label.
  - **Abweichung BUG-06:** Unbekannte Skillnamen werden **nicht** registriert. In einer Probe zählt ein unbekannter oder fehlender Skill als „fehlt“ (Attributbonus doppelt). Neue Skills entstehen nur über `SkillRegistry.add` (validierter Vorschlag).

## 7. Punktepools und Grenzen (FP-033)

Quelle: `Player.js` `#evaluatePointPoolState`, `increaseSkill`, `config.default.yaml` `formulas.character_creation`.

| Größe | Default-Formel | Level 1 (7 Attribute, 21 Skills) |
|---|---|---|
| Attributpunkte gesamt | `ceil(level * (number_of_attributes / 2))` | 4 |
| Skillpunkte gesamt | `level * ceil(number_of_skills / 5)` | 5 |
| Maximaler Attributwert | `infinity` | – |
| Maximaler Skillwert | `infinity` | – |

- Frei = gesamt − ausgegeben. Attribute geben ab 10 aus (Werte unter 10 bringen Punkte zurück), Skills ab 1 (nie negativ). Freie Punkte werden berechnet, nie gespeichert.
- Formelvariablen wie in Legacy: `level`, `number_of_attributes`, `number_of_skills`, `attribute.<id>.value|bonus`, `attribute_modified.<id>.value|bonus`, `skill.<id>` (IDs mit `_` statt `-`).
- **Abweichung:** Legacy prüfte den Pool nur in `increaseSkill`. Jetzt prüft **jeder** Schreibweg (`set_attribute`, `set_skill`, `increase_skill`): Eine Erhöhung braucht genug freie Punkte, eine Senkung ist immer erlaubt.
- **Abweichung BUG-07:** Einheitliche Grenzen: Attribut `min_attribute` (1) bis `max_attribute`, Skill `min_skill` (0) bis `max_skill`, Level 1 bis `max_level` (20) für jeden Weg (Erstellung, `set_level`, XP). Legacy hatte 3–18, 1–20 oder keine Grenze und kein Levelmaximum beim Level-up.

## 8. Gesundheit (FP-036)

Quelle: `Player.js` `#calculateBaseHealth`, `setLevel`, `setAttribute`, `#reconcileHealthAfterStatusEffectChange`, `applyStatusEffectNeedBarsToAll`.

- `max_health = max(1, floor(base_health_per_level + (Gesundheitsattribut / 2) * (level + 1)))`, Default `base_health_per_level = 15`, Gesundheitsattribut `constitution` (effektiver Wert).
- Gesundheit darf gebrochen sein und liegt immer zwischen 0 und max.
- **Regeneration:** pro Spielminute `max * health_regen_percent_per_minute / 100`, Default 0,01736111111 % (≈ 25 % pro Tag), gedeckelt bei max. Negative Zeitspannen sind ein Fehler (`time_backwards`); die Aufteilung einer Zeitspanne ändert das Ergebnis nicht (Property-Test).
- **Änderung der maximalen Gesundheit** (Attribut, Statuseffekt): Ein Anstieg erhöht die aktuelle Gesundheit um denselben Betrag (gedeckelt), ein Abfall kürzt nur auf das neue Maximum. Entfällt der Buff später, wird die gewonnene Gesundheit nicht wieder abgezogen.
  - **Entscheidung:** So verlangen es die Legacy-Tests `player.status_effect_health_scaling`, die im Referenzlauf rot waren (4 Tests). Die Regel ist hier umgesetzt und getestet.
- **Level:** Level-up über XP heilt vollständig (Legacy `levelUp`). Eine GM-Leveländerung (`set_level`) behält das Verhältnis Gesundheit/Maximum (Legacy `setLevel`).

## 9. Erfahrung und Level (FP-035)

Quelle: `Player.js` `addExperience`, `#scaleExperienceAwardForLevel`, `#processExperienceOverflow`; `Events.js:16597`.

- Spielvergabe: Betrag 0 bis `max_xp_per_event` (100, höchster Wert in `defs/experience_point_values.yaml`), sonst `xp_out_of_range`. Skalierung ab Level 2: `betrag / (level / 2)`.
- Ab `xp_threshold` (100) steigt das Level; der Überschuss wird mit `xp_rollover_multiplier` (2/3) übernommen, mehrere Level-ups in einem Schritt sind möglich.
- GM-Vergabe (`raw`): ohne Deckel, Skalierung und 2/3-Faktor; XP fällt nie unter 0.
- Auf `max_level` sammelt sich XP weiter an, ohne weiteres Level.
- **Abweichung BUG-03:** Legacy skalierte doppelt (Events multiplizierte mit Ortslevel/Spielerlevel, danach teilte `addExperience` noch einmal) und hatte keinen Deckel. Jetzt wird genau einmal skaliert. Der Ortslevel-Faktor aus `Events.js` entfällt; die KI schlägt nur den Basiswert vor.
- **Party (Entscheidung):** Vergibt ein Spieler XP, bekommt jedes Party-Mitglied den **ursprünglichen** Betrag, skaliert mit dem **eigenen** Level. So beschreibt es der Legacy-Testtitel in `player.experience_scaling`. Der Legacy-Code multiplizierte zusätzlich mit Quell-/Ziellevel; bei gleichem Level ist das Ergebnis identisch (einziger getesteter Fall). NPC-Vergaben werden nicht geteilt.

## 10. Statuseffekte (FP-038)

Quelle: `StatusEffect.js`, `status_effect_list.js`, `Player.js` `applyStatusEffectNeedBarsToAll`, `addStatusEffect`, `clearExpiredStatusEffects`.

- Ein Effekt hat Attribut- und Skill-Modifikatoren, Bedürfnis-Deltas **pro Minute** (`bar: "health"` wirkt auf die Gesundheit) und eine Restdauer in ganzen Spielminuten. `None` = permanent (Legacy: `-1`, `permanent`, `continuous`).
- Die Modifikatoren der eigenen Effekte fließen automatisch in alle effektiven Werte ein, also auch in Proben und maximale Gesundheit.
- Gleiche `id` ersetzt den alten Effekt. Ändert Hinzufügen, Entfernen oder Ablauf die maximale Gesundheit, gilt die Regel aus §8.
- **Ablauf genau am Ende der Dauer:** Ein 10-Minuten-Effekt ist nach 9 Minuten noch aktiv (Rest 1) und nach 10 Minuten entfernt. Bedürfnis-Deltas wirken nur für die Minuten, in denen der Effekt aktiv war.
- **Entscheidung:** Die Restdauer ist eine ganze Zahl ≥ 1; Legacy-Freitextdauern (`"2 hours"`, `instant`) werden nicht geparst (F-04, Architektur §7.6). Die KI liefert Minuten.

## 11. Zeitfortschritt und Bedürfnisleisten (FP-039)

Quelle: `defs/need_bars.yaml`, `Player.js` `applyNeedBarChange`, `#resolveNeedBarMagnitudeDelta`, `#resolveNeedBarAudienceForActor`, `#resolveNeedBarThreshold`.

- **Reihenfolge pro Zeitschritt** (`advance_time`, wie Legacy): Regeneration → Bedürfnisraten → Statuseffekte (Deltas, dann Ablauf). Negative Zeitspannen sind ein Fehler.
- Leisten sind Daten (YAML): food, stamina, rest, mana mit min/max, Startwert, Rate pro Minute, Zielgruppe und Schwellen.
- **Zielgruppe:** Spieler nutzen `player`-Leisten. NPCs nutzen `party`-Leisten, solange sie in der Party sind oder es einmal waren, und `non_party`-Leisten außerhalb der Party. Gespeichert werden beim Spieler die `player`-Leisten, bei NPCs `party` und `non_party`. Inaktive Leisten ticken nicht und lassen sich nicht ändern (`inactive_need_bar`).
- **Änderungen** nur in Stufen `small`/`medium`/`large` oder `all` (auf Maximum bzw. Minimum). Betrag: zuerst die Tabelle der Leiste, dann die globale `need_values`, sonst 10 % / 17,5 % / 25 % der Spanne (Legacy-Konstanten). Ergebnis immer auf min..max begrenzt.
- `hide_increase_to_max`: Ein Auffüllen auf das Maximum wird als „nicht im Verlauf“ markiert (Stamina).
- **Schwelle** = die höchste Schwelle ≤ Wert. Die Prompt-Sätze (`%CHARACTER%`) bleiben Daten für die Prompts (B4).
- **Entscheidung:** `relative_to_level` ist in allen mitgelieferten Leisten `false` und nicht umgesetzt.

## 12. Tod und Kampfunfähigkeit (FP-037)

Quelle: `Player.js` `isDead`-Setter, `finalizeTurn`.

- **Tod:** Gesundheit 0, Ausrüstung abgelegt, Inventar fallengelassen (die Funktion gibt es für den Ort zurück). Party-Mitglieder bleiben als Leiche erhalten; alle anderen bekommen einen Countdown von 5 Zügen, der in `finalize_turn` sinkt. Bei 0 kann die Leiche entfernt werden.
- **Kampfunfähig:** ändert die Gesundheit nicht. Tote können nicht kampfunfähig werden.
- **Wiederbeleben** setzt Tod, Kampfunfähigkeit und Countdown zurück; Gesundheit mindestens 1. **Abweichung BUG-11:** Legacy-`/heal` ließ „Deceased“ stehen.
- **Entscheidung (F-04):** Legacy hielt Tod und Kampfunfähigkeit zusätzlich als Statuseffekte mit englischen Texten („Deceased“, „Incapacitated“). Hier sind es Flags am Akteur; die Anzeige übersetzt das Frontend.
- Tote regenerieren nicht.

## 13. Inventar, Währung und Ausrüstung (FP-042, FP-043)

Quelle: `api.js` `/api/things/:id/give|drop|split-stack|merge-stacks`, `Player.js` `adjustCurrency`, `equipItem`, `equipItemInSlot`, `#preserveHealthRatioAfterGearChange`, `defs/gear_slots.yaml`.

- Ein Inventar ordnet Gegenstands-IDs eine Stapelgröße ≥ 1 zu (die Gegenstandsmodelle folgen in B2).
- **Übertragen:** ganzer Stapel (behält die ID) oder Teilmenge (braucht eine neue ID). **Teilen:** 1 ≤ Menge < Stapel. **Zusammenführen:** zwei verschiedene Stapel; ob sie gleichartig sind, prüft der Aufrufer.
- Jede Operation gelingt ganz oder wirft, bevor sich etwas ändert. Die Gesamtmenge bleibt erhalten (Property-Test über 2000 Zufallsoperationen).
- Ausgerüstete Gegenstände lassen sich nicht übertragen (`item_equipped`), wie in Legacy.
- **Abweichung:** Währung ≥ 0; wer mehr ausgibt, als er hat, bekommt `insufficient_funds`. Legacy setzte stillschweigend auf 0.
- **Ausrüstung:** 13 Slottypen mit 17 Slots, Slot-IDs als Slugs (`right-hand`). Ohne Slotangabe wird der erste freie Slot des Typs genommen, sonst der erste (der alte Gegenstand wird ersetzt). Ein Gegenstand belegt höchstens einen Slot.
- **Abweichung:** Fehler sind typisiert (`item_not_found`, `not_equippable`, `unknown_slot`, `incompatible_slot`); Legacy gab `true`, `false` oder einen Fehlertext zurück.
- Ein Ausrüstungswechsel behält das Verhältnis Gesundheit/Maximum (`preserve_health_ratio`, Legacy-Verhalten). Anders als bei Statuseffekten (§8).

## 14. Kampf (FP-095, nur Formeln)

Quelle: `api.js` `computeAttackOutcome` (ca. Zeilen 21560–21790), `resolveWeaponData`, `resolveDamageEffectivenessMultiplier`, `config.default.yaml` `baseWeaponDamage`.

```
Levelbonus      = ceil(Angreiferlevel / 2)
Treffer-Gesamt  = W20 + Angriffsskill + Levelbonus + Attributmod + Umstände
Verteidigung    = min(beste Verteidigung, Verteidigerlevel + 5)
                  (Ausweichen/Abwehren: + floor(Verteidigerlevel / 2); eigener Verteidigungsskill ohne Bonus)
Treffer-DC      = 10 + Verteidigerlevel + Verteidigung
Treffergrad     = (Gesamt − DC) / 5;  Treffer, wenn Gesamt ≥ DC
Waffenschaden   = 5 + max(1, Waffenlevel) × Rating   (Rating = Seltenheits-Schadensmultiplikator, waffenlos 0,5)
Schaden         = max(0, 1 + round(Waffenschaden × min(0,75 + Grad/4, 2) + Schadensattributmod + Levelbonus) − Zähigkeitsmod)
```

- `round` mit JS-Semantik (.5 rundet auf).
- Wirksamkeit 1–5 multipliziert den Schaden mit 0 / 0,5 / 1 / 2 / 3; bei 0,5 wird aufgerundet.
- **Abweichung BUG-05:** Umstände wie bei Proben (±5 pro Eintrag, ±10 Summe), Würfel-Override 1–20, unbekannte Wirksamkeit ist ein Fehler (Legacy: Faktor 1).
- Attributmodifikatoren kommen aus der einen Bonusformel (§6, BUG-02).
- Flächenangriffe sind dieselbe Formel je Ziel; die Orchestrierung (Ziele, Reihenfolge) folgt mit dem Spielzug (B5/B6).
