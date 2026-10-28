# Spielregeln

> Verbindliche Beschreibung der Formeln in `backend/app/domain/rules` und `backend/app/domain/characters`.
> Alle Formeln sind pro Kampagne konfigurierbar (`CampaignRules`, `GET/PUT …/rules`); die Werte hier sind die Standardwerte.

## 1. Zufall

- `Rng` ist SplitMix64. Der gesamte Zustand ist **eine** Ganzzahl (`state`), wird mit der Kampagne gespeichert und liefert nach dem Laden exakt dieselbe Folge.
- `randint(a, b)` nutzt Rejection Sampling, also keine Modulo-Verzerrung.
- Die Domäne importiert kein `random`; jeder Wurf bekommt den RNG übergeben.

## 2. Würfelnotation

`[N]dS[kh|kl|dh|dl K][±M]`, z. B. `1d20`, `4d6dl1`, `2d8+3`. Grenzen: 1–100 Würfel, 1–1000 Seiten. Das Ergebnis (`DiceRoll`) enthält alle Würfe, die behaltenen Würfe, den Modifikator und die Summe und geht so ins Zugprotokoll. Vorteil entspricht `2d20kh1`. Reroll und explodierende Würfel gibt es nicht.

## 3. Formeln

Formeln werden mit `ast` geparst und über eine Whitelist ausgewertet, **nie** mit `eval`.

- Zahlen, `+ - * /`, `^` als Potenz (rechtsassoziativ), unäres Minus, Klammern. `-2^2` ergibt −4.
- Variablen; Punktnamen wie `attribute.strength.value` laufen durch verschachtelte Mappings.
- `infinity` = `1e100`.
- Funktionen: `abs`, `round` (.5 rundet nach oben), `floor`, `ceil`, `min`, `max`, `clamp(x, lo, hi)`.
- Jeder Fehler (unbekannte Variable, Division durch null, Überlauf, nicht endliches Ergebnis) ist ein `FormulaError`. Maximale Länge: 500 Zeichen.

## 4. Proben

```
Gesamt = W20 + Fertigkeit + Attributbonus × (2, falls die Fertigkeit fehlt) + Umstände
Margin = Gesamt − DC
```

### 4.1 Schwierigkeit und DC

Der DC hängt vom Ortslevel (`level`) ab:

| Schwierigkeit | Formel | Level 1 | Level 10 |
|---|---|---|---|
| trivial | `0` | 0 | 0 |
| easy | `10 + level` | 11 | 20 |
| medium | `floor(15 + level * 1.1)` | 16 | 26 |
| hard | `floor(20 + level * 1.2)` | 21 | 32 |
| very_hard | `floor(25 + level * 1.3)` | 26 | 38 |
| legendary | `floor(30 + level * 1.4)` | 31 | 44 |

- DC = `ceil(Formelwert)`.
- Beim Laden der Regeln wird für Level 1–20 geprüft, dass der DC mit der Schwierigkeit nicht sinkt; sonst ist die Konfiguration ungültig.
- Ein unbekanntes Schwierigkeitslabel ist ein Fehler (`unknown_difficulty`). Labels werden normalisiert (`"Very Hard"` → `very_hard`).

### 4.2 Ergebnisgrade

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
- Die Reihenfolge der Margins wird für Level 1–20 geprüft: `critical_success ≥ major_success ≥ success ≥ barely_succeeded > failure ≥ major_failure ≥ critical_failure`.
- Bei Schwierigkeit `trivial` ist das Ergebnis mindestens `success`.
- Plausibilität `trivial` → `automatic_success`, `implausible` → `implausible_failure`, jeweils ohne Wurf.

### 4.3 Umstände und Würfelvorgabe

Umstandsmodifikatoren pro Eintrag höchstens ±5, Summe höchstens ±10, sonst `circumstance_out_of_range`. Ein vorgegebener Würfelwert (Spielleiter, eigener Wurf) muss 1–20 sein, sonst `die_out_of_range`.

## 5. Vergleichende Probe

- Beide Seiten würfeln W20 (zuerst der Handelnde) und addieren Fertigkeit und Attributbonus (doppelt ohne Fertigkeit). Umstände gelten nur für den Handelnden.
- Margin = eigenes Gesamt − Gesamt des Gegners; Einteilung wie in §4.2 (Modus `normal`).
- **Gleichstand gewinnt der Handelnde** (Margin 0 = `barely_succeeded`).

## 6. Akteur, Attribute und Fertigkeiten

- Spieler und NPC sind ein Modell (`Actor`, `is_npc`). Ein neuer Akteur hat alle 7 Attribute auf ihrem Standard (10), jede registrierte Fertigkeit auf 1 und volle Gesundheit.
- **Effektiver Wert** = Basis + Summe aller Modifikatoren für dieses Ziel: Ausrüstung (nach Seltenheit skalierte Boni), Module, Implantate, Statuseffekte, Ortseffekte.
- **Attributbonus:** `floor((value - 10) / 2)`, konfigurierbar als `attribute_modifier`, **eine** Formel für Proben, Kampf und Punktepools. Bei Attribut 10 gibt es +0. Wer leichtere Proben will, setzt `attribute_modifier: "floor(value / 2)"` (gilt dann überall).
- **Fertigkeits-IDs** sind Slugs der Namen (`"Sleight of Hand"` → `sleight-of-hand`); die Suche geht ohne Groß-/Kleinschreibung über ID oder Label. Unbekannte Fertigkeiten werden nicht automatisch registriert: In einer Probe zählt eine unbekannte Fertigkeit als „fehlt“ (Attributbonus doppelt). Neue Fertigkeiten entstehen nur über einen validierten Vorschlag.

## 7. Punktepools und Grenzen

| Größe | Standardformel | Level 1 (7 Attribute, 21 Fertigkeiten) |
|---|---|---|
| Attributpunkte gesamt | `ceil(level * (number_of_attributes / 2))` | 4 |
| Fertigkeitspunkte gesamt | `level * ceil(number_of_skills / 5)` | 5 |
| Maximaler Attributwert | `infinity` | – |
| Maximaler Fertigkeitswert | `infinity` | – |

- Frei = gesamt − ausgegeben. Attribute geben ab 10 aus (Werte unter 10 bringen Punkte zurück), Fertigkeiten ab 1. Freie Punkte werden berechnet, nie gespeichert.
- Formelvariablen: `level`, `number_of_attributes`, `number_of_skills`, `attribute.<id>.value|bonus`, `attribute_modified.<id>.value|bonus`, `skill.<id>` (IDs mit `_` statt `-`).
- **Jeder** Schreibweg (`set_attribute`, `set_skill`, `increase_skill`) prüft den Pool: Eine Erhöhung braucht genug freie Punkte, eine Senkung ist immer erlaubt. Senkungen werden vor Erhöhungen verrechnet, die Reihenfolge einer Anfrage spielt keine Rolle.
- Der Spieler gibt freie Punkte auf dem Charakterblatt aus (Attribut oder Fertigkeit je +1) und kann jederzeit **alles zurücksetzen** (`POST …/player/points/reset`): jedes Attribut auf 10, jede Fertigkeit auf 1, alle Punkte wieder frei. Sinkt dadurch die maximale Gesundheit, wird nur gekürzt (§8).
- Einheitliche Grenzen für jeden Weg (Erstellung, `set_level`, XP): Attribut `min_attribute` (1) bis `max_attribute`, Fertigkeit `min_skill` (0) bis `max_skill`, Level 1 bis `max_level` (20).

## 8. Gesundheit

- `max_health = max(1, floor(base_health_per_level + (Gesundheitsattribut / 2) * (level + 1)))`, Standard `base_health_per_level = 15`, Gesundheitsattribut `constitution` (effektiver Wert).
- Gesundheit darf gebrochen sein und liegt immer zwischen 0 und max.
- **Regeneration:** pro Spielminute `max * health_regen_percent_per_minute / 100`, Standard 0,01736111111 % (≈ 25 % pro Tag), gedeckelt bei max. Negative Zeitspannen sind ein Fehler (`time_backwards`); die Aufteilung einer Zeitspanne ändert das Ergebnis nicht (Property-Test).
- **Änderung der maximalen Gesundheit** durch Attribut oder Statuseffekt: Ein Anstieg erhöht die aktuelle Gesundheit um denselben Betrag (gedeckelt), ein Abfall kürzt nur auf das neue Maximum. Entfällt der Buff später, wird die gewonnene Gesundheit nicht wieder abgezogen.
- **Level:** Ein Level-up über XP heilt vollständig. Eine Leveländerung durch die Spielleitung (`set_level`) behält das Verhältnis Gesundheit/Maximum.

## 9. Erfahrung und Level

- Vergabe im Spiel: Betrag 0 bis `max_xp_per_event` (100), sonst `xp_out_of_range`. Skalierung ab Level 2: `betrag / (level / 2)`, genau einmal; die KI schlägt nur den Basiswert vor.
- Ab `xp_threshold` (100) steigt das Level; der Überschuss wird mit `xp_rollover_multiplier` (2/3) übernommen, mehrere Level-ups in einem Schritt sind möglich.
- Vergabe durch die Spielleitung (`raw`): ohne Deckel, Skalierung und 2/3-Faktor; XP fällt nie unter 0.
- Auf `max_level` sammelt sich XP weiter an, ohne weiteres Level.
- **Gruppe:** Bekommt der Spieler XP, bekommt jedes Gruppenmitglied den ursprünglichen Betrag, skaliert mit dem eigenen Level. NPC-Vergaben werden nicht geteilt.
- NPC-Level-ups bringen Fähigkeiten für die neuen Level (`abilities_per_level` je neuem Level, ältere Lücken werden nicht aufgefüllt) und verteilte Punkte (per KI vorgeschlagen, geprüft).
- **NPC-Start:** Eine neu erzeugte Figur (Ortsausbau, feindliche Ankunft, nachgefüllte `npc_appear`-Skizze) bekommt Fähigkeiten und Zauber, die zu ihrer Art und Stufe passen: ein Bauer keine oder eine bescheidene, ein großer Zauberer mehrere starke. Höchstens `abilities_per_level` Fähigkeiten je Stufe und höchstens 6 Zauber, jeder Name einmal; Überzähliges wird verworfen, die Figur bleibt. Die Stärke folgt wie beim Spieler der Stufe.
- Szene: Jeder Prompt zeigt bei den anwesenden lebenden Figuren deren Fähigkeiten und Zauber samt Kosten und vorhandenem Mana.

### 9.1 Fähigkeiten

- Fähigkeiten sind erzählerisch (Name, Kurztext, Beschreibung, Art `Active`/`Passive`/`Triggered`) und haben **keine eigene Stufe**: Jede wirkt mit der Stärke einer Figur ihres aktuellen Levels und wächst so mit. Die KI bekommt sie bei jedem Zug mit genau diesem Hinweis.
- **Wann gelernt wird:** `ability_schedule` bestimmt, welche Aufstiege Fähigkeiten bringen: `kind: every` mit `every: n` (jede n-te Stufe; Standard jede Stufe) oder `kind: fibonacci` (Stufen 1, 2, 3, 5, 8, 13 …). Auf den anderen Stufen wird nichts geschuldet und nichts angeboten; das gilt auch für den Start (Startausrüstung) und das Vergessen-um-zu-lernen an der Grenze. NPCs lernen weiter jede Stufe. Zauber lernt der Spieler in der Geschichte, nicht per Stufenplan.
- Eine Figur von Level n hat insgesamt `abilities_per_level ×` (Zahl der Stufen ≤ n, die der Plan bringt; Standard: n) Fähigkeiten (Standard 3 je Stufe). Fehlen welche, wartet beim Spieler der nächste Aufstieg auf seine Wahl: Die KI bietet `ability_options_per_level` (6) neue an, nie einen bekannten oder abgelehnten Namen; gewählt wird, was noch fehlt, höchstens `abilities_per_level`. Nicht gewählte Optionen gelten als abgelehnt. Solange eine Wahl offen ist, ruhen Züge und Bewegung (409 `pending_choice`).
- Der Spieler kann jede gelernte Fähigkeit bearbeiten (Name, Texte, Art); der Name bleibt eindeutig (`duplicate`). Er kann auch eigene hinzufügen (`POST …/player/abilities`) und einzelne vergessen (`DELETE …/player/abilities?name=`). Fehlen danach Fähigkeiten für sein Level, öffnet sich die nächste Wahl (außer an der Grenze).
- **Grenze:** `max_abilities` (0 = keine) begrenzt die Fähigkeiten des Spielers. Unter der Grenze wird nur angeboten, was bis zur Grenze passt. Hinzufügen über die Grenze lehnt das Backend ab (`ability_limit`).
- **An der Grenze** entscheidet `forget_to_learn` (Standard aus): Aus bringt keine neuen Fähigkeiten mehr. An bietet jeder Aufstieg einmal neue Optionen; der Spieler wählt bis zu `abilities_per_level` und vergisst für jede genau eine bekannte, oder er wählt keine und behält alle. Der Aufstieg, dessen Wahl getroffen ist, steht in `ability_swap_level`. NPCs haben keine Grenze.
- Die Spielleitung kann alle Fähigkeiten einer Figur vergessen lassen (`respec_abilities`), der Spieler seine eigenen auf dem Charakterblatt (`POST …/player/abilities/reset`); er wählt sie danach Level für Level neu.
- **Fähigkeiten sind keine Zauber:** Magische Wirkungen (Feuer schleudern, Teleportieren, Heilen durch Magie …) sind immer Zauber. Fähigkeiten sind Talente, Eigenschaften, Techniken oder Kniffe. Das steht in jeder Anweisung, die Fähigkeiten erzeugt (Start, Aufstieg, NPC-Aufstieg).

### 9.2 Zauber

- Ein Zauber hat Name, Beschreibung, Wirkung und Manaverbrauch (`low`/`medium`/`high`), aber **keine eigene Stufe**: Wie eine Fähigkeit wirkt er mit der Stärke einer Figur des aktuellen Levels; die KI bekommt das bei jedem Zug mit.
- Kosten: `cost_formula` mit `baseCost` (Standard 10/25/50 nach Verbrauch), `level` (das Level des Zaubernden) und `usageRank` (1–3). Standard ist `baseCost`: Die Manaleiste (0–1000) wächst nicht mit, steigende Kosten würden starke Zauberer schwächer machen. Eine Kampagne kann sie mit `level` skalieren lassen.
- Wirken: Das Backend zieht die Kosten vor der Erzählung ab; reicht das Mana nicht, misslingt der Zauber (`implausible_failure`).
- NPCs wirken ihre eigenen Zauber im NPC-Zug (`spell` in der Aktion): Dieselbe Kostenregel zieht ihr Mana ab; reicht es nicht, misslingt der Zauber, sein Angriff entfällt und die Erzählung erfährt es. Unbekannte Zauber werden mit Notiz übergangen.
- Der Spieler kann jeden gelernten Zauber bearbeiten (Name, Beschreibung, Wirkung, Manaverbrauch); die ID bleibt, der Name eindeutig (`already_known`), die Kosten folgen dem neuen Verbrauch. Szene und Charakterblatt zeigen dieselben Kosten (aus `spell_lines`).
- Der Spieler kann alle Zauber vergessen (`POST …/player/spells/reset`), einzelne vergessen (`DELETE …/player/spells/{id}`) und eigene hinzufügen (`POST …/player/spells`).
- **Grenze:** `max_spells` (0 = keine) begrenzt die Zauber des Spielers; Hinzufügen über die Grenze lehnt das Backend ab (`spell_limit`). An der Grenze mit `forget_to_learn` aus lernt er in der Geschichte keine neuen (der Vorschlag wird mit `spell_limit` verworfen, die KI erfährt die Grenze im Spielstand). Mit `forget_to_learn` an wartet ein neu gelernter Zauber in `pending_spells`, bis der Spieler einen bekannten dafür vergisst oder den neuen ziehen lässt (`POST …/player/spell-swap`); bis dahin ruhen Züge (409 `pending_choice`, `spell_swap`).
- Lernen: in der Geschichte (Lehrer, Buch, Schriftrolle, Eingebung; Änderung `spell_learned`). Eine Figur, die nach Klasse oder Hintergrund Magie wirkt, beginnt mit 1–3 passenden Zaubern (in einer Welt ohne Magie mit keinem).

## 10. Statuseffekte

- Ein Effekt hat Attribut- und Fertigkeitsmodifikatoren, Bedürfnis-Deltas **pro Minute** (`bar: "health"` wirkt auf die Gesundheit) und eine Restdauer in ganzen Spielminuten. `None` = permanent.
- Die Modifikatoren fließen automatisch in alle effektiven Werte ein, also auch in Proben und maximale Gesundheit.
- Gleiche `id` ersetzt den alten Effekt. Ändert Hinzufügen, Entfernen oder Ablauf die maximale Gesundheit, gilt §8.
- **Ablauf genau am Ende der Dauer:** Ein 10-Minuten-Effekt ist nach 9 Minuten noch aktiv (Rest 1) und nach 10 Minuten entfernt. Bedürfnis-Deltas wirken nur für die Minuten, in denen der Effekt aktiv war.
- Die Restdauer ist eine ganze Zahl ≥ 1; Freitextdauern werden nie geparst, die KI liefert Minuten.
- Der Spieler kann eigene Statuseffekte anlegen, bearbeiten und entfernen (`…/player/status-effects`): Name, Beschreibung, Restdauer (leer = permanent). Ein angelegter Effekt hat keine Modifikatoren; beim Bearbeiten bleiben ID, Modifikatoren und Bedürfnis-Deltas, die Gesundheit ändert sich also nicht. Entfernen gleicht die Gesundheit wie in §8 ab.

## 11. Zeitfortschritt und Bedürfnisleisten

- **Reihenfolge pro Zeitschritt** (`advance_time`): Regeneration → Bedürfnisraten → Statuseffekte (Deltas, dann Ablauf). Negative Zeitspannen sind ein Fehler.
- Leisten sind Daten (`defs/need_bars.yaml`): food, stamina, rest, mana mit min/max, Startwert, Rate pro Minute, Zielgruppe und Schwellen.
- **Zielgruppe:** Spieler nutzen `player`-Leisten. NPCs nutzen `party`-Leisten, solange sie in der Gruppe sind oder es einmal waren, und `non_party`-Leisten sonst. Inaktive Leisten ticken nicht und lassen sich nicht ändern (`inactive_need_bar`).
- **Änderungen** nur in Stufen `small`/`medium`/`large` oder `all` (auf Maximum bzw. Minimum). Betrag: zuerst die Tabelle der Leiste, dann die globale `need_values`, sonst 10 % / 17,5 % / 25 % der Spanne. Ergebnis immer auf min..max begrenzt.
- `hide_increase_to_max`: Ein Auffüllen auf das Maximum erscheint nicht im Verlauf (Stamina).
- **Schwelle** = die höchste Schwelle ≤ Wert. Die Schwellensätze (`%CHARACTER%`) sind Daten für die Prompts.
- `relative_to_level` ist in allen mitgelieferten Leisten `false` und nicht umgesetzt.

## 12. Tod und Kampfunfähigkeit

- **Tod:** Wer durch Schaden oder einen Effekt (Gift, Blutung) auf Gesundheit 0 fällt, stirbt; das entscheidet die Regel, nicht die KI. Ohne Tod außer Gefecht setzen geht nur über „kampfunfähig“. Beim Tod: Gesundheit 0, Ausrüstung abgelegt, Inventar fallengelassen (zu dem, was dort schon liegt; ohne Ort behält es die Leiche). Gruppenmitglieder bleiben als Leiche erhalten; alle anderen bekommen einen Countdown von 5 Zügen, danach kann die Leiche entfernt werden. Ein toter Spieler kann keine Züge mehr spielen (`player_dead`). Die Abenteuer-Ansicht zeigt dann statt der Eingabe „Du bist tot“ mit dem Weg zu den Spielständen; Tote und Kampfunfähige sind in der Szene markiert.
- **Kampfunfähig:** ändert die Gesundheit nicht. Tote können nicht kampfunfähig werden.
- **Wiederbeleben** setzt Tod, Kampfunfähigkeit und Countdown zurück; Gesundheit mindestens 1.
- Tod und Kampfunfähigkeit sind Flags am Akteur, keine Statuseffekte mit Text; die Anzeige übersetzt das Frontend.
- Tote regenerieren nicht.

## 13. Inventar, Währung und Ausrüstung

- Ein Inventar ordnet Gegenstands-IDs eine Stapelgröße ≥ 1 zu.
- **Übertragen:** ganzer Stapel (behält die ID) oder Teilmenge (neue ID). **Teilen:** 1 ≤ Menge < Stapel. **Zusammenführen:** zwei verschiedene, gleichartige Stapel.
- Jede Operation gelingt ganz oder wirft, bevor sich etwas ändert. Die Gesamtmenge bleibt erhalten (Property-Test über 2000 Zufallsoperationen).
- Ausgerüstete Gegenstände lassen sich nicht übertragen (`item_equipped`).
- Währung ist ≥ 0; wer mehr ausgibt, als er hat, bekommt `insufficient_funds`.
- **Traglast:** `getragen = Σ Gewicht × Stapel` über das ganze Inventar (ausgerüstet und implantiert eingeschlossen, Behälterinhalt in jeder Tiefe; ohne Gewicht zählt 0). `Tragkraft = max(0, effektives carry_attribute) × carry_kg_per_point`, Standard `strength` × 5 kg; fehlt das Attribut, zählt 10. Über der Tragkraft ist die Figur **überladen**: Nichts wird abgelehnt (Aufheben, Kauf, Belohnung gelingen), aber jede Reise des Spielers (Ausgang, Schnellreise, Reise im Zug) dauert `ceil(Minuten × overloaded_travel_factor)`, Standard 1,5; Fahrzeuge nicht. Der Charakterbogen zeigt die Last immer, die Szene nur bei Überladung; der Prompt nennt sie.
- **Ausrüstung:** 13 Slottypen mit 17 Slots, Slot-IDs als Slugs (`right-hand`). Ohne Slotangabe wird der erste freie Slot des Typs genommen, sonst der erste (der alte Gegenstand wird ersetzt). Ein Gegenstand belegt höchstens einen Slot.
- Fehler sind typisiert (`item_not_found`, `not_equippable`, `unknown_slot`, `incompatible_slot`).
- Ein Ausrüstungswechsel behält das Verhältnis Gesundheit/Maximum (anders als Statuseffekte, §8).
- **Seltenheit:** Attributboni der Ausrüstung werden nach Seltenheit und Stufe skaliert; seltenere Gegenstände behalten mehr der vorgeschlagenen Boni (`defs/rarities.yaml`, gewürfelt mit dem Kampagnen-RNG).

## 14. Kampf

```
Levelbonus      = ceil(Angreiferlevel / 2)
Treffer-Gesamt  = W20 + Angriffsfertigkeit + Levelbonus + Attributbonus + Umstände
Verteidigung    = min(beste Verteidigung, Verteidigerlevel + 5)
                  (Ausweichen/Abwehren: + floor(Verteidigerlevel / 2); eigene Verteidigungsfertigkeit ohne Bonus)
Treffer-DC      = 10 + Verteidigerlevel + Verteidigung
Treffergrad     = (Gesamt − DC) / 5;  Treffer, wenn Gesamt ≥ DC
Waffenschaden   = 5 + max(1, Waffenlevel) × Rating   (Rating = Seltenheits-Schadensmultiplikator, waffenlos 0,5)
Schaden         = max(0, 1 + round(Waffenschaden × min(0,75 + Grad/4, 2) + Schadensattributbonus + Levelbonus) − Zähigkeitsbonus)
```

- `round`: .5 rundet auf.
- Wirksamkeit 1–5 multipliziert den Schaden mit 0 / 0,5 / 1 / 2 / 3; bei 0,5 wird aufgerundet. Eine unbekannte Wirksamkeit ist ein Fehler.
- Umstände und Würfelvorgabe wie bei Proben (§4.3).
- Flächenangriffe sind dieselbe Formel je Ziel.

### 14.1 Initiative, Runden und Überraschung (nach D&D 5e)

```
Initiative          = W20 + Attributbonus(Geschicklichkeit)      (ohne das Attribut: Wert 10)
Passive Wahrnehmung = 10 + Wahrnehmungswerte (Fertigkeit + Attributbonus, wie bei Proben)
Heimlichkeit        = W20 + Heimlichkeitswerte
Kampfdauer          = ceil(Runden × 6 s / 60) Minuten
```

- **Wurf:** einmal pro Kampf, wenn er beginnt; die Reihenfolge gilt für den ganzen Kampf. Gleichstand: höherer Attributwert, dann die Seite des Spielers. Wer später dazukommt, würfelt beim Eintreten; wer geht, fällt heraus. Überladen (§13) würfelt mit Nachteil. Attribut, Rundenlänge und die Optionen unten stehen in `rules.combat.initiative`.
- **Vorteil / Nachteil:** zwei W20, der höhere bzw. niedrigere zählt; beide Würfel stehen im Ergebnis.
- **Züge:** Die Eingabe des Spielers ist sein Zug. Zwischen zwei Eingaben handeln alle nach ihm in dieser Runde und alle vor ihm in der nächsten, jeder in seinem Platz (Begleiter eigenständig). Ein Zug beginnt damit, dass die Reaktion zurückkommt.
- **Kampfbeginn durch den Spieler:** Greift der Spieler an, wird zuerst gewürfelt. Schnellere Gegner handeln vor seinem ersten Angriff; seine Aktion wird dann nicht ausgeführt (`outpaced`) und steht für seinen Zug wieder im Eingabefeld. Beginnt der Kampf in der Erzählung oder durch Begleiter, läuft die Reihenfolge nach dem Spieler weiter.
- **Hinterhalt:** Wer versteckt angreift oder lauert, würfelt Heimlichkeit gegen die passive Wahrnehmung jedes Ziels. Erreicht jeder Wurf den Wert, ist das Ziel überrascht. Das geht in beide Richtungen: der Spieler mit `ambush`, versteckte feindliche NPCs, sobald sie zuschlagen.
- **Überraschung:** Standard (2014): Überraschte verlieren ihren ersten Zug und haben bis dahin keine Reaktion. Option `surprise: disadvantage` (2024): Überraschte würfeln die Initiative mit Nachteil.
- **Unsichtbare Angreifer:** Ein versteckter Angreifer und Angriffe auf Ziele, die den Hinterhalt nicht bemerkt haben, haben Vorteil.
- **Gelegenheitsangriffe:** Wer einen Kampf durch einen Ausgang verlässt, wird von jedem handlungsfähigen Gegner mit Reaktion einmal angegriffen, in Initiativereihenfolge. `disengage` verhindert das, kostet aber den Angriff dieses Zuges. Abschaltbar mit `opportunity_attacks: false`.
- **Bereithalten:** Mit `ready` hält der Spieler seine Angriffe bis zu einem Auslöser zurück. Handelt der Auslöser, gehen sie vorher los und verbrauchen die Reaktion. Bis zum nächsten Zug des Spielers nicht ausgelöst, verfallen sie.
- **Regelangriffe:** Ein Gegner ohne Planeintrag (oder wenn der Plan scheitert) greift nach Regeln an: geführte Waffe, Spieler zuerst, dann dessen Gruppe. Ein gefallenes Ziel wird durch das nächste ersetzt. Scheitert die Erzählung, bleiben die gewürfelten Ergebnisse.
- **Zeit:** Im Kampf vergehen keine Aktionsminuten. Endet der Kampf (kein handlungsfähiger Gegner mehr hier oder das Ende in der Erzählung), vergeht die Kampfdauer.
- **Grenzen:** Im Kampf handeln höchstens 6 Gegner und 2 andere Figuren pro Abschnitt (`combat_npc_turns`), in Initiativereihenfolge ausgewählt.
