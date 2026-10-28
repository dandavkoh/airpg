# Produktvision

## 1. Was das Spiel ist

Ein **Solo-Tabletop-Rollenspiel mit KI-Spielleitung**, das in jeder Welt spielt. Die Spielerin oder der Spieler beschreibt frei, was die Figur tut. Die KI erzählt, und das Spiel sorgt mit echten Regeln, echten Würfeln und einem dauerhaften Weltzustand dafür, dass Entscheidungen Gewicht haben und Konsequenzen bleiben.

Welten sind frei wählbar: Weltprofile (Fantasy, Raumstation, Gegenwart …) legen Ton, Kalender, Regeln und Aussehen fest und lassen sich selbst anlegen.

## 2. Zentrale Spielerfahrung

1. **Freie Aktion, faire Auflösung.** Alles darf versucht werden. Unplausibles wird begründet abgelehnt. Riskantes wird mit einer echten W20-Probe aufgelöst: Fertigkeit, Attribut, Umstände, DC nach Schwierigkeit und Ortslevel.
2. **Eine Welt, die sich erinnert.** Orte, Regionen, NPCs, Gegenstände, Fraktionen, Quests und Zeit bleiben bestehen. NPCs haben Erinnerungen (von Anfang an eine eigene Vorgeschichte), Ziele und mehrachsige Zuneigung.
3. **Eine Welt, die lebt.** Tageszeit, Kalender, Jahreszeiten und Wetter. Geplante und zufällige Ereignisse. NPCs haben Tagesabläufe, reisen selbst und handeln mit Konsequenzen, auch wenn der Spieler nicht dabei ist; was sie tun, erfährt der Spieler bei seiner Rückkehr.
4. **Fortschritt.** Level, Fähigkeiten zur Auswahl, Ausrüstung mit Seltenheit, Crafting, Handel, Module, Implantate, Zauber, Quests mit Belohnungen, Ruf bei Fraktionen.
5. **Erzählqualität.** Aktive Reduktion von Floskeln und Wiederholungen („Slop“), Kontextkompression nach Szenen, Lorebooks, Mysterien und Plotnotizen.

## 3. Rolle der KI

Die KI hat vier Rollen:

- **Erzählerin** (Prosa),
- **Deuterin** (welche Probe ist nötig, ist die Aktion plausibel),
- **Vorschlagende** (welche Zustandsänderungen ergeben sich aus der Erzählung),
- **Generatorin** (Welt, NPCs, Gegenstände, Quests).

Sie entscheidet **nie** verbindlich:

- Würfe, DCs, Ergebnisgrade, Schaden, XP, Zeit und Mengen berechnet das Backend.
- Jeder Vorschlag wird gegen ein Schema und gegen die Spielregeln geprüft und nur angewendet, wenn er gültig ist. Ungültiges geht mit einer Fehlerliste zur Reparatur an das Modell zurück oder wird mit Grund abgelehnt.
- Ein Zug wirkt ganz oder gar nicht.

**Anbieter:** jeder, den LiteLLM per HTTP ansprechen kann, extern (OpenRouter, NVIDIA …) oder selbstgehostet (Ollama, vLLM, llama.cpp-Server, LM Studio …). Die Konfiguration steht ausschließlich in Umgebungsvariablen des Backends. Die Anwendung startet oder verwaltet keine Modellserver.

## 4. Spielregeln

- Die Regeln sind reine, getestete Python-Funktionen. Formeln und Grenzwerte sind pro Kampagne konfigurierbar (`CampaignRules`), aber nur in typisierter Form.
- Zufall kommt aus einem Seed-RNG pro Kampagne. Jeder Wurf ist im Zugprotokoll nachvollziehbar.
- Details: [rules.md](rules.md).

## 5. Qualitätsziele

| Ziel | Messgröße |
|---|---|
| Verlässlichkeit | Kein Spielstandverlust bei Absturz: atomare Writes, Snapshots, Wiederherstellung. |
| Nachvollziehbarkeit | Jede Zustandsänderung ist einem Zug, einem Wurf oder einem Vorschlag zuordenbar. |
| Kostenkontrolle | Wenige KI-Aufrufe pro Zug mit festem Budget; Hintergrundprompts sind abschaltbar. |
| Robustheit | Ein KI-Ausfall führt zu einer verständlichen Meldung, nie zu einem kaputten Zustand. |
| Sicherheit | Keine Secrets in Frontend, Logs oder Git; keine Prozessausführung; Bind nur lokal. |
| Testbarkeit | Alle Tests laufen offline; Smoke-Tests gegen echte Provider nur auf ausdrücklichen Wunsch. |

## 6. Sprache

- Die Oberfläche gibt es auf Englisch und Deutsch.
- Die Geschichte wird in jeder Sprache erzählt, die das Modell beherrscht; die Sprache wird pro Kampagne gewählt.
- Alles, was das Spiel berechnet (Zeit, Mengen, Würfe, Kategorien), bleibt sprachneutral. Ein „bis Mittag“ oder „1.000 Münzen“ wird nie als Text geparst, sondern vom Modell als Zahl geliefert und vom Backend geprüft.

## 7. UX- und Designprinzipien

- **Lesen steht im Mittelpunkt.** Der Erzähltext bekommt die beste Typografie und den meisten Raum.
- **Atmosphäre passend zur Welt.** Themes `fantasy` (Pergament, Tinte, Glut und Gold), `cyberpunk` (Bildschirmflächen, Terminal-Text, digitale Würfel) und `journal` (Notizbuch der Gegenwart), zentral umschaltbar. Animationen nur, wo sie Bedeutung tragen, und immer mit `prefers-reduced-motion`. Details: [Architektur §6.1](architecture.md#61-themes).
- **Ergebnisse verstehen.** Würfe zeigen Würfel, Summe, DC und Grad. Änderungen werden gruppiert angezeigt („+1 Heiltrank“, „Hunger: deutlich gesunken“).
- **Kein Rätselraten bei Fehlern.** Jede Meldung sagt, was passiert ist und was man tun kann.
- **Zugänglich und responsiv.** Volle Tastaturbedienung, Kontrast nach WCAG AA, die Kernschleife ist am Handy vollständig nutzbar.
- **Klare Bereiche:** Abenteuer, Charakter, Gruppe, Quests, Karte, Welt, Story-Tools, Spielleitung.

## 8. Funktionsumfang

- **Welt:** Region- und Ortsgenerierung bei Bedarf, verschachtelte Regionen, Karten mit Listenalternative, Reise mit Reisezeit, Schnellreise, Favoriten, Fahrzeuge, Ortsgefahr.
- **Charakter:** Attribute, Fertigkeiten, Fähigkeiten, Level, Gesundheit, Statuseffekte, Bedürfnisse, Ausrüstung, Inventar.
- **Anpassung und Magie:** Item-Module mit Sockeln, Implantate, Zauber mit Mana.
- **Soziales:** Dispositionen, Fraktionen und Ruf, Gruppe, NPC-Erinnerungen.
- **Systeme:** Quests mit Angeboten und Fristen, Crafting, Handel mit Feilschen, Behälter, Kampf mit Flächenangriffen, NPC-Züge.
- **Zeit:** Kalender, Wetter, geplante und zufällige Ereignisse, Countdown-Tracker.
- **Erzählung:** Slop-Reduktion, Szenenzusammenfassungen, Plot-Hintergrundprompts, Mysterien, Lorebooks, Neuigkeiten.
- **Werkzeuge:** Spielleitermodus (Präfixe, Slash-Befehle, Bearbeitungsdialoge), Story-Tools mit Export, Statistik, Spielstände, optionale Bildgenerierung.

## 9. Bewusst nicht enthalten

| Nicht enthalten | Grund |
|---|---|
| Plugin- und Mod-System | Kein Code-Laden zur Laufzeit (Sicherheit). Erweiterungen sind normale Domänenmodule. |
| Prozessverwaltung für Modelle, CLI-Bridges | Die App startet keine Prozesse. Selbstgehostete Server sind als Provider voll nutzbar. |
| Web-Editor für Provider und Keys, Log-Viewer, Selbstneustart | Secrets und Betrieb gehören nicht in die Oberfläche. |
| Benutzerkonten | Vorbereitet, nicht gebaut; die Anwendung ist für eine lokale Person gedacht. |

Was als Nächstes kommen kann, steht im [Backlog](backlog.md).
