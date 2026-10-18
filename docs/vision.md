# Produktvision

> Status: Planung, Stand 2026-10-11, aktualisiert mit den Entscheidungen E-02, E-04, F-01 bis F-04.
>
> **Kennzeichnung:**
> - **[IST]** ist im Altprojekt belegt, mit Quelle in [feature-parity.md](feature-parity.md).
> - **[ZIEL]** ist eine geplante Produktentscheidung.
> - **[NEU]** ist eine neue Funktion, die nicht zum Original gehört.

## 1. Ziel des Spiels

Ein **Solo-Tabletop-Rollenspiel mit KI-Spielleitung**, das in jeder Welt spielt. Die Spielerin oder der Spieler beschreibt frei, was die Figur tut. Die KI erzählt, und das Spiel sorgt mit echten Regeln, echten Würfeln und einem dauerhaften Weltzustand dafür, dass Entscheidungen Gewicht haben und Konsequenzen bleiben.

**[IST]** Das Altprojekt beschreibt sich selbst so: „turns an OpenAI-compatible language model into a solo tabletop game master“ (`legacy/README.md`). Es ist setting-agnostisch: Weltprofile werden selbst angelegt oder per KI erzeugt.

## 2. Zentrale Spielerfahrung

1. **Freie Aktion, faire Auflösung.**
   - Alles darf versucht werden.
   - Unplausibles wird begründet abgelehnt.
   - Riskantes wird mit einer echten W20-Probe aufgelöst: Skill, Attribut, Umstände, DC nach Schwierigkeit und Ortslevel.
   - **[IST]** (FP-001 bis FP-004)
2. **Eine Welt, die sich erinnert.**
   - Orte, Regionen, NPCs, Gegenstände, Fraktionen, Quests und Zeit bleiben bestehen.
   - NPCs haben Erinnerungen, Ziele, mehrachsige Zuneigung und Beziehungen untereinander.
   - **[IST]** (FP-040, FP-044, FP-045, FP-060 ff.)
3. **Eine Welt, die sich bewegt – und lebt.**
   - Tageszeit, Kalender, Jahreszeiten, Wetter.
   - Geplante und zufällige Ereignisse, NPCs handeln abseits der Szene.
   - **[IST]** (FP-018, FP-029, FP-069 bis FP-072)
   - **[NEU] Lebendige Welt (NF-14):** NPCs haben Tagesabläufe und Ziele, sind zu passenden Tageszeiten an passenden Orten, reisen selbst durch die Welt und handeln mit Konsequenzen, auch wenn der Spieler nicht dabei ist. Im Altprojekt gibt es davon nur eine KI-Kurznotiz zweimal pro Spieltag.
4. **Fortschritt.**
   - Level, Fähigkeiten zur Auswahl, Ausrüstung, Crafting, Handel, Quests mit Belohnungen, Ruf bei Fraktionen.
   - **[IST]**
5. **Erzählqualität.**
   - Aktive Reduktion von Floskeln und Wiederholungen („Slop“).
   - Kontextkompression nach Szenen statt nach Zeilen.
   - **[IST]** (FP-021 bis FP-023)

## 3. Kernfunktionen (Zielumfang)

Der Zielumfang ist die **vollständige Funktionsparität** mit dem Altprojekt, mit Ausnahme von Plugins und Mods. Hinzu kommen technische Verbesserungen. Die priorisierte Liste steht in [feature-parity.md](feature-parity.md):

| Tier | Inhalt | Umfang |
|---|---|---|
| P0 | Kernschleife | 38 Features |
| P1 | Große Systeme | 57 Features |
| P2 | Spielleiterwerkzeuge, Bilder, Lore | 34 Features |
| P3 | Komfort, Wartung, Debug (meist zurückgestellt) | 15 Features |

## 4. Rolle der KI

**[ZIEL]** Die KI hat vier Rollen:

- **Erzählerin** (Prosa),
- **Deuterin** (welche Probe ist nötig, ist die Aktion plausibel),
- **Vorschlagende** (welche Zustandsänderungen ergeben sich aus der Erzählung),
- **Generatorin** (Welt, NPCs, Gegenstände, Quests).

Sie ist **nie** die Instanz, die verbindlich entscheidet:

- Würfe, DCs, Ergebnisgrade, Schaden, XP, Zeit und Mengen berechnet das Backend.
- Jeder Vorschlag der KI wird gegen ein Schema und gegen die Spielregeln geprüft und nur dann angewendet, wenn er gültig ist.
- Ein Zug wirkt ganz oder gar nicht.

**[IST]** Im Altprojekt rechnet die KI zwar nicht, sie kann aber über Tool-Calls direkt mutieren, und einige Werte sind unbegrenzt (BUG-03, BUG-05, BUG-06). Genau das korrigiert die Zielarchitektur.

**Anbieter:**

- Es ist jeder Anbieter möglich, den LiteLLM unterstützt.
- Die Konfiguration erfolgt ausschließlich über Umgebungsvariablen des Backends.
- Getestet wird zunächst mit OpenRouter.
- **Alle Anbieter sind möglich**, externe wie selbstgehostete (Ollama, vLLM, llama.cpp-Server, LM Studio …). Entscheidung E-02.
- Die Anwendung startet oder verwaltet selbst keine Modellserver; diese laufen separat.

## 5. Verantwortung der Spielregeln

- **[ZIEL]** Die Regeln liegen als reine, getestete Python-Funktionen vor. Formeln und Grenzwerte sind konfigurierbar (`CampaignRules`), aber nur in typisierter Form.
- **[ZIEL]** Zufall kommt aus einem Seed-RNG pro Kampagne. Jeder Wurf ist im Zugprotokoll nachvollziehbar.
- **[ZIEL]** Belegte Regelfehler des Altprojekts werden nicht übernommen (BUG-01 bis BUG-14). Ein Beispiel: Die DC für „schwer“ lag dort unter der für „mittel“.

## 6. Qualitätsziele

Die Kennzahlen werden in B8 und F8 gemessen.

| Ziel | Messgröße |
|---|---|
| Verlässlichkeit | Kein Spielstandverlust bei Absturz: atomare Writes, Snapshots, Wiederherstellung. |
| Nachvollziehbarkeit | Jede Zustandsänderung ist einem Zug, einem Wurf oder einem Vorschlag zuordenbar. |
| Kostenkontrolle | ≤ 3 KI-Aufrufe pro normalem Zug (Legacy: 4–7); Hintergrundprompts sind abschaltbar und budgetiert. |
| Robustheit | Ein KI-Ausfall führt zu einer verständlichen Meldung und Retry-Möglichkeit, nie zu einem kaputten Zustand. |
| Sicherheit | Keine Secrets in Frontend, Logs oder Git; keine Prozessausführung; Standard-Bind nur lokal. |
| Testbarkeit | Alle Tests laufen offline; externe Smoke-Tests nur auf ausdrücklichen Wunsch. |

## 6a. Sprache [ZIEL, NF-12]

- Die Oberfläche ist auf Englisch, Deutsch kommt über i18n hinzu.
- Die Geschichte kann in jeder Sprache erzählt werden, die das Modell beherrscht. Die Sprache wird pro Kampagne gewählt.
- Alles, was das Spiel berechnet (Zeit, Mengen, Würfe, Kategorien), bleibt sprachneutral. Ein deutsches „bis Mittag“ oder „1.000 Münzen“ wird nie als Text geparst, sondern vom Modell als Zahl geliefert und vom Backend geprüft.

## 7. UX- und Designprinzipien

- **[ZIEL] Lesen steht im Mittelpunkt.** Der Erzähltext bekommt die beste Typografie und den meisten Raum. Die übrigen Panels ordnen sich unter.
- **[ZIEL] Atmosphäre ohne Lärm, passend zum Setting.** Das Aussehen folgt der Welt, die gespielt wird (Themes, Entscheidung F-05): im Fantasy-Theme dunkle, warme Flächen, Pergament und Tinte, Akzente in Glut und Gold, Erzähltext erscheint wie Tinte auf Papier, magische Hervorhebungen; im Cyberpunk-Theme Bildschirmflächen, Terminal-Text und digitale Würfel; im Tagebuch-Theme die Gegenwart als Notizbuch bzw. Smartphone. Das Theme wechselt zentral wie Dark/Light-Mode; neue Themes lassen sich von der Entwicklung einfach ergänzen oder entfernen. Texturen nur im Hintergrund. Animationen nur, wo sie Bedeutung tragen, etwa beim Erscheinen der Erzählung, beim Würfelergebnis oder beim Zugfortschritt, und alle respektieren `prefers-reduced-motion`. Details: [Architektur §6.1](architecture.md#61-themes-entscheidung-f-05-des-nutzers-2026-10-18).
- **[ZIEL] Ergebnisse verstehen.** Würfe zeigen Würfel, Summe, DC und Grad. Änderungen werden gruppiert angezeigt („+1 Heiltrank“, „Hunger: deutlich gesunken“).
- **[ZIEL] Kein Rätselraten bei Fehlern.** Jede Fehlermeldung sagt, was passiert ist und was man tun kann.
- **[ZIEL] Zugänglich und responsiv.** Volle Tastaturbedienung und Kontrast nach WCAG AA. Am Handy ist die Kernschleife (lesen, handeln, Charakter ansehen) vollständig nutzbar.
- **[IST]** Die bestehende UI hat viele Funktionen in über 43 Modals; mobile Navigation und Tooltips sind vorhanden. Die neue UI ordnet sie in klare Bereiche: Abenteuer, Charakter, Party, Quests, Karte, Welt, Story-Tools.

## 8. Bestehende Kernfunktionen

Kurzliste, vollständig in [feature-parity.md](feature-parity.md):

- **Welt:** Region- und Ortsgenerierung mit Stubs, Karten, Reise mit Reisezeit, Schnellreise, Fahrzeuge.
- **Charakter:** Attribute, Skills, Fähigkeiten, Level, Gesundheit, Statuseffekte, Bedürfnisse, Ausrüstung, Inventar.
- **Anpassung und Magie** (im Original als Mods, laut F-02 Teil des Spiels): Item-Module mit Sockeln, Implantate, Zauber mit Mana (FP-180 bis FP-182).
- **Soziales:** Dispositionen, Beziehungen, Fraktionen und Ruf, Party, NPC-Erinnerungen.
- **Systeme:** Quests mit Bestätigung, Crafting (vier Modi), Handel mit Feilschen, Behälter, Kampf mit Flächenangriffen, NPC-Züge.
- **Zeit:** Kalender, Wetter, geplante und zufällige Ereignisse.
- **Erzählung:** Slop-Reduktion, Szenenzusammenfassungen, Plot-Hintergrundprompts, Mystery-Fäden, Tracker, Lorebooks.
- **Werkzeuge:** Spielleiterwerkzeuge (Präfixe, Slash-Befehle, Bearbeitungsdialoge), optionale Bildgenerierung.

## 9. Geplante Verbesserungen (Ausschnitt; vollständig: TI-01 bis TI-14)

- Atomare Spielstände, Snapshots, Undo-Grundlage (TI-02).
- Validierte und begrenzte KI-Vorschläge mit atomarem Zug (TI-03).
- Reproduzierbare Würfe (TI-04).
- Sichere Standardkonfiguration und Secrets nur in der Umgebung (TI-05, TI-06).
- Fester API-Vertrag (TI-07).
- Import der Legacy-Spielstände (TI-12).
- Weniger KI-Aufrufe pro Zug (TI-10).

## 10. Neue Funktionen [NEU]

Diese Funktionen folgen nach der Parität (NF-01 bis NF-08):

- Initiative und Kampfrunden
- Undo des letzten Zuges
- Spieler-Journal
- Versteckte Gegenstände und Ausgänge
- Kampagnenübersicht (Teil von P0)
- Optional mechanische Fähigkeiten und Szenenillustration

Benutzerkonten sind nur vorbereitet.

## 11. Ausdrücklich ausgeschlossen

| Ausgeschlossen | Begründung |
|---|---|
| Plugin- und Mod-System, Mod-Inhalte (EX-01 bis EX-05) | Vorgabe des Auftrags. Die Inhalte der vier Daten-Mods für Bedürfnisse werden als normale optionale Definitionen übernommen, da das Bedürfnissystem zum Kern gehört. |
| CLI-Bridges (Codex, Cline, Kimi), Prozessverwaltung für lokale Modelle (llama.cpp-Router) | Keine HTTP-Provider bzw. Prozessstart durch die App; Sicherheitsrisiko. Selbstgehostete Server sind als Provider trotzdem voll nutzbar. |
| Web-Editor für Provider-Konfiguration und Keys, `/set`-Befehl, Log-Viewer, Selbstneustart | Sicherheitsrisiken (SEC-01 bis SEC-05). |
| Zurückgestellt (DEFERRED, nicht ausgeschlossen) | TinyBrain, LiveDeslop, Vision-Upload, Bildvarianten, ComfyUI, KI-Itemsuche, Wartungs- und Reparaturbefehle, produktiver Import alter Spielstände. |

## 12. Abgrenzung: aktueller Stand und Zielbild

| | Heute (2026-10-11) | Zielbild |
|---|---|---|
| Code | Altprojekt `legacy/` (Node.js), unverändert | `backend/` (FastAPI) und `frontend/` (React); `legacy/` bleibt als Referenz erhalten |
| Neue Anwendung | **existiert nicht** – nur Planungsdokumente | per `docker compose up` lauffähig |
| Spielstände | keine Nutzer-Spielstände vorhanden (F-01) | Kampagnen im Volume; mitgelieferte Startinhalte (NF-13) |
| Sprache | nur Englisch | UI en/de (i18n), Erzählung in beliebiger Kampagnensprache |
| Tests | Legacy: 2235 von 2290 grün | neue Suite offline grün; Smoke auf Wunsch |
