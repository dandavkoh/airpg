# Session-Plan

> Ausführungsreihenfolge der Umsetzung, zugeschnitten auf **eine Claude-Sitzung pro Session**.
> Dieses Dokument legt nur die **Reihenfolge und den Zuschnitt** fest. Was in einer Phase genau zu tun ist (Schritte, Tests, Akzeptanzkriterien, Risiken), steht weiterhin in [backend.md](backend.md) und [frontend.md](frontend.md).
> Stand: Planung, 2026-10-11. Fortschritt wird in [../progress.md](../progress.md) protokolliert.

## Wie eine Session abläuft

1. **Start.** Der Nutzer startet eine neue Sitzung mit diesem Prompt:
   > Lies `AGENTS.md` und `docs/progress.md`. Führe Session **Sxx** gemäß `docs/roadmap/sessions.md` aus.

   Alternativ gibt es pro Phase einen ausführlichen Loop-Prompt (Mission, Lektüre, Prüfungen, Abschlusskriterium) in [prompts.md](prompts.md).

   Dieser Prompt ist die **ausdrückliche Freigabe** für genau diese Session (`AGENTS.md` §2). S10 braucht zusätzlich die Freigabe für externe KI-Aufrufe im Prompt.
2. **Einlesen.** Die Sitzung liest:
   - den Eintrag der Session in diesem Dokument;
   - die referenzierten Roadmap-Abschnitte;
   - die betroffenen Bereichsregeln (`backend/AGENTS.md` oder `frontend/AGENTS.md`);
   - die zugehörigen Legacy-Quellen.
3. **Eingangsprüfung.** Die vorhandenen Tests laufen und sind grün. Ist eine vorherige Session nicht sauber abgeschlossen, wird nur das repariert und gemeldet. Es wird nichts Neues begonnen.
4. **Umsetzung, nur im Umfang der Session.** Ergibt sich unterwegs mehr Arbeit als geplant, gilt:
   - Die Session wird sauber abgeschlossen, mit grünen Tests.
   - Der Rest wird in `progress.md` als Übertrag vermerkt.
   - Es wird nicht die nächste Session mitgemacht.
5. **Abschluss.**
   - Tests sind grün.
   - Die Doku ist aktualisiert: Paritätsstatus, README-Status, Roadmap-Abweichungen.
   - Ein Eintrag in `progress.md` hält fest: erledigt, Testzahlen, offene Punkte, Übertrag, nächste Session.
   - Ein Vorschlag für die Commit-Nachricht wird gemacht. **Den Commit legt der Nutzer an.**
   - Danach hält die Sitzung an.

**Größe einer Session:** ein in sich geschlossenes, getestetes Ergebnis von etwa 300–1500 Zeilen Code plus Tests. Wird eine Session zu groß, wird sie bei der Planung aufgeteilt, etwa in S25a und S25b. Die bestehenden IDs werden dabei nicht umnummeriert.

## Meilensteine

| Nach | Was man hat |
|---|---|
| S10 | Getestete Regeln, Persistenz und KI-Anbindung. Echte KI ist per Smoke-Test bestätigt. |
| S14 | **Spielbar über die API**: neues Spiel, Züge mit Proben, Bewegung, Speichern und Laden. |
| S21 | **Spielbar im Browser per Docker**: Abenteuer-Ansicht, Charakterbogen, Inventar, Quests. |
| S39 | Alle großen Systeme: Zeit, Wetter, Kampf, Party, Fraktionen, Crafting, Handel, Module und Zauber, Karten. |
| S42 | **Lebendige Welt**: NPCs leben und handeln selbstständig nach Tageszeit und Zielen. |
| S51 | Volle Parität, gehärtet, abgenommen. |

## Sessions

Legende: **B** = Backend, **F** = Frontend, **I** = Integration. Die IDs beziehen sich auf [feature-parity.md](../feature-parity.md).

### Fundament

| Session | Roadmap | Inhalt | Features | Ergebnis / Abnahme |
|---|---|---|---|---|
| S01 | B0 | Backend-Gerüst: uv-Projekt, Settings, Fehlerformat, JSON-Logging mit Redaktion, `/health`, Test- und Lint-Setup, minimales Dockerfile | TI-01, TI-06, TI-13 | `uv run pytest` grün; `/api/v1/health` liefert 200; Kanarien-Key erscheint nicht im Log |
| S02 | B1 (1–3) | Seed-RNG, sicherer Formelparser, Proben, Ergebnisgrade, DC-Formeln; `docs/rules.md` | FP-003, FP-004, TI-04, BUG-01/04/05 | Regel-Tests grün, Abdeckung ≥ 90 % |
| S03 | B1 (4–5) | Akteur, Attribute, Skills, Punktepools, Gesundheit, XP und Level | FP-030–033, FP-035, FP-036, BUG-02/03/06/07 | wie S02 |
| S04 | B1 (6–9) | Statuseffekte, Bedürfnisse, Tod und Kampfunfähigkeit, Inventar- und Ausrüstungsregeln, Kampfformeln | FP-037–039, FP-042, FP-043, FP-095 (Formeln) | wie S02 |
| S05 | B2 (1–2, 7) | Weltmodell und `GameState`: Orte, Regionen, Ausgänge, Dinge, Quests, Fraktionen, Zeit- und Kalendertypen, Sprache; Invarianten; `docs/data-model.md` | Datenteil FP-060–097, FP-180–182, TI-15 | Modell- und Invarianten-Tests grün |
| S06 | B2 (3–5) | Persistenz: atomarer Store, Repository, Snapshots, Papierkorb, Migrationen | FP-100–102, TI-02, TI-11, NF-06 | Atomaritäts-, Pfad- und Roundtrip-Tests grün |
| S07 | B2 (6) | Legacy-Testkorpus: 28 Spielstände laden, Modell-Lücken schließen | TI-12 | 28 von 28 Spielständen geladen; Quell-Hashes unverändert |
| S08 | B3 (1–3, 7) | KI-Gateway: `AI_PROVIDERS`/`AI_ROUTES` (auch selbstgehostet), LiteLLM-Gateway, Fehlerhierarchie, Fake-Gateway, `/ai/health` | FP-110–112, FP-114, TI-05 | Alle Fehlerpfade offline getestet; kein Netzwerk in der Suite |
| S09 | B3 (4–6) | Strukturierte Ausgaben, Reparatur-Retry, Budget, Jinja2-Basisprompts, Sprachneutralitäts-Tests | FP-113, FP-115–117, FP-119, FP-125, TI-09, TI-10, TI-15 | Schema- und Retry-Tests grün |
| S10 | B4 | **Externer Smoke-Test (eigene Freigabe nötig):** Text, Struktur, Streaming, Kontext, Erzählung auf Deutsch; `docs/ai-provider-notes.md` | – | Smoke grün oder Fehlschläge mit Ursache dokumentiert; Annahme A-04 aktualisiert |

### Kernschleife: spielbar über die API

| Session | Roadmap | Inhalt | Features | Ergebnis / Abnahme |
|---|---|---|---|---|
| S11 | B5 (1–2) | Command-Katalog P0, `ProposedChange`-Schemas, Validierung, atomare Anwendung, `CampaignRules` | FP-012, FP-013, TI-03 | Für jeden Änderungstyp sind gültig, ungültige Referenz, Grenzverletzung und Typfehler getestet |
| S12 | B5 (5, 6a) | Generierung: Weltprofil, Startregion und Orte, NPCs, Items, Stub-Expansion; Startprofile und Demo-Kampagne | FP-060–062, FP-076, FP-080, FP-104, NF-13, FP-089 | Generierung mit Fake-KI deterministisch; Stub wird genau einmal expandiert |
| S13 | B5 (6–8) | Kampagnen-API, neues Spiel, Bewegung über Ausgänge, Spiel-Intro | FP-047, FP-063, FP-064, FP-027, NF-12 (Sprachfeld) | API-Tests; Szenarien REG-1 bis REG-6 nachgebaut |
| S14 | B5 (3–4) | Zug-Pipeline: Deuten → Probe → Erzählen → Extrahieren; Idempotenz, Zugprotokoll, SSE; Quests Basis | FP-001, FP-002, FP-090 (Basis), FP-016 (Backend) | Kompletter Spielfluss als Integrationstest; ≤ 3 KI-Aufrufe pro Zug; **Meilenstein** |

### Spielbar im Browser

| Session | Roadmap | Inhalt | Features | Ergebnis / Abnahme |
|---|---|---|---|---|
| S15 | F0 | Frontend-Gerüst, i18n (en/de), generierter API-Client, SSE-Client | TI-07, NF-12 (UI) | Build, Typecheck und Tests grün |
| S16 | F1 | Designsystem mit Theme-System (F-05): semantische Tokens, Themes `fantasy`, `cyberpunk`, `journal`, Schriften je Theme, Primitives, Zustandskomponenten, Effekt-Grundlage, `/_design` mit Theme-Umschalter | NF-15 | axe ohne kritische Funde und Kontrastprüfung grün in jedem Theme; Theme per Ordner anleg- und entfernbar |
| S17 | F2 | App-Shell, Kampagnenliste, Snapshots, Diagnose, Sprach- und Standard-Theme-Umschalter | FP-100/101 (UI), NF-06, NF-15 | Komponenten- und E2E-Tests |
| S18 | F3 | Neues Spiel und Weltprofil (Basis), Startprofile, Kampagnensprache, Theme im Weltprofil (kleines additives Backend-Feld) mit Vorschau | FP-149, FP-076, FP-048, NF-13, NF-15 | E2E: neues Spiel mit Fake-KI |
| S19 | F4 | Abenteuer-Ansicht: Verlauf, Eingabe, Live-Erzählung, Wurfkarten, Änderungen, Szene, Ausgänge; Theme-Effekte für Erzählung und Würfel | FP-140, FP-026, FP-156, NF-15 | E2E mit 3 Zügen und Bewegung, auch bei 375 px, je Theme |
| S20 | F5 | Charakterbogen, Lebensbalken und Bedürfnisse, Inventar, Ausrüstung, Quests; **Fähigkeitswahl (Basis)**, vorgezogen aus S37 (Entscheidung des Nutzers 2026-10-18) | FP-141, FP-143, FP-042/043 (UI), FP-034 (UI-Basis) | E2E: Item ausrüsten, Quest annehmen, Level-up → Fähigkeiten wählen → Zug wieder möglich |
| S21 | I (1) | Docker Compose (dev und prod), nginx mit SSE, Volume, Healthchecks, Backup und Restore; **Übertrag (2026-10-18):** Bundle ohne Secrets prüfen, Compose-Bind auf `127.0.0.1`, Proxy-Limit (Body-Größe, SSE-Timeouts) | – | `docker compose up` → spielbar; Kampagne übersteht Neustart; **Meilenstein** |

### Große Systeme

| Session | Roadmap | Inhalt | Features | Ergebnis / Abnahme |
|---|---|---|---|---|
| S22 | B6 (d) | Weltzeit, Tag/Nacht, Kalender, Jahreszeiten, Wetter | FP-069–071 | Szenarien TIME-1 bis TIME-3 |
| S23 | B6 (d) | Geplante Ereignisse und Zufallsereignisse | FP-072, FP-018, BUG-09 | Szenarien EVENT-* |
| S24 | F6 | Anzeige von Uhrzeit, Tageszeit, Jahreszeit und Wetter; Weltprofil-Editor vollständig inklusive Kalender; **Übertrag (2026-10-18):** eigene Weltprofile bearbeiten und löschen (Papierkorb); Kalender einer Kampagne ersetzen (UI für `PUT …/calendar`) | FP-070/071 (UI), FP-150 | Komponententests; Formatierung aus Indizes |
| S25 | B6 (b) | Kampf: Angriffe, Flächenangriffe, Kampfstatus, NPC-Züge | FP-095–097, BUG-14 | Szenarien COMBAT-1 bis COMBAT-3 |
| S26 | F6 | Kampf-UI: Angriffskarten, Lebensbalken von NPCs, NPC-Züge im Verlauf | FP-095 (UI) | E2E: Kampfrunde |
| S27 | B6 (c) | Party, Dispositionen, Beziehungen, Fraktionen und Ansehen, NPC-Aliase, Erinnerungen | FP-040, FP-041, FP-044–046, FP-054, FP-092 | Szenarien REL-* und FAST-4 |
| S28 | F6 | Party-Tab, Fraktionen-Tab, NPC-Ansicht; **Übertrag (2026-10-18):** Backend: NPCs aus `npc_appear` vollständig nachgenerieren, NPC-Level-ups (PROG-9), NPC-Fertigkeiten nach `/respec_skills` neu verteilen (war bereits mit B8-09/B8-03/B8-04 in S49 erledigt, festgestellt 2026-10-19) | FP-142, FP-144 | E2E |
| S29 | B6 (e) | Behälter, Stapel, Crafting (4 Modi) | FP-081–083 | Crafting-Tests pro Modus |
| S30 | B6 (e) | Handel und Feilschen | FP-084, BUG-12 | Abrechnung atomar; Sitzung übersteht Save und Reload |
| S31 | F6 | Dialoge für Crafting, Behälter und Handel; **Übertrag (2026-10-18):** Ablegen, Geben, Teilen und Zusammenlegen im Inventar (aus S20) | FP-155 | E2E |
| S32 | B6 (j) | Item-Module, Implantate, Zauber mit Mana | FP-180–182 | Tabellentests nach Legacy-Spezifikation |
| S33 | F6 | Modul-Werkbank, Implantat-Slots, Zauberliste; **Übertrag (2026-10-18):** Implantat-Slots und Zauber im Charakterbogen (aus S20) | FP-180–182 (UI) | E2E: Modul einbauen, Zauber wirken |
| S34 | B6 (f) | Quests vollständig, Quest-Checks, Housekeeping, Tracker | FP-090, FP-091, FP-014, FP-053, BUG-13 | Belohnungen werden genau einmal vergeben |
| S35 | B6 (a, h) | Präfixe, Zug-Sperren, Aktionsvorschläge, Fähigkeitsauswahl | FP-006, FP-007, FP-009, FP-015, FP-020, FP-034 | Szenarien PROG-* |
| S36 | B6 (g, k) | Erzählqualität: Kontextkompression, Slop, Tropen, Sprachlisten (en/de), Hintergrundjobs, Kurzbeschreibungen | FP-021–023, FP-025, FP-079, NF-12 | Budget-Tests; Detektoren pro Sprache |
| S37 | F6 | Fähigkeitswahl **vollständig** (Ausbau der Basis aus S20, Liste in Roadmap F6), Präfixhilfe, Aktionsvorschläge, Quest-UI vollständig, Prompt-Guidance, Seite „Regeln & Darstellung“; **Übertrag (2026-10-18):** Liste „FP-034 vollständig“ in Roadmap F6; Quest pausieren, aufgeben, bearbeiten, Ziel per Hand; E2E-Fake: Questangebot nur in dem Zug, der „for work“ fragt (heute in jedem folgenden Zug der Kampagne) | FP-034, FP-015, FP-025 (UI), FP-151 | E2E |
| S38 | B6 (i) | Schnellreise mit Serverprüfung, Favoriten, Karten-Endpunkte | FP-065–067, BUG-08 | Szenarien FAST-* |
| S39 | F6 | Regions- und Weltkarte (Cytoscape) mit Listen-Alternative; Favoriten | FP-146, FP-148 | E2E und axe; **Meilenstein** |

### Lebendige Welt (neu, NF-14)

| Session | Roadmap | Inhalt | Features | Ergebnis / Abnahme |
|---|---|---|---|---|
| S40 | B6 (l) | NPC-Simulation I: Tagesabläufe (Ort je Tageszeit), deterministische Bewegung über Ausgänge mit Reisezeit, Anwesenheit an Orten | NF-14 | Mit festem Seed: NPC ist nachts zu Hause, tagsüber am Arbeitsort; Bewegung kostet Reisezeit |
| S41 | B6 (l) | NPC-Simulation II: Ziele und Agenden; wichtige NPCs handeln abseits der Szene über validierte Vorschläge mit Budget; Konsequenzen in der Welt (Quests, Fraktionen, Handel) | NF-14, FP-029 | Offscreen-Aktionen laufen durch dieselbe Validierung; Budget wird eingehalten |
| S42 | F6 | Weltgeschehen sichtbar: Gerüchte und Neuigkeiten, bekannte Aufenthaltsorte von NPCs, „Was ist passiert, während ich weg war“ | NF-14, FP-028 | E2E; **Meilenstein** |

### Weitere Systeme, Spielleitung, Bilder

| Session | Roadmap | Inhalt | Features | Ergebnis / Abnahme |
|---|---|---|---|---|
| S43 | B7 | Spielleitermodus, Admin-Commands, Slash-Befehle, `/rp`-Schalter, Export | FP-005, FP-008, FP-010, FP-017, FP-019, FP-160–162, FP-166, FP-167 | Ohne Spielleitermodus liefern Admin-Routen 403 |
| S44 | B7 | Fahrzeuge, Ortsgefahr, feindliche Ankünfte, versteckte NPCs und Wahrnehmung | FP-068, FP-073, FP-052, BUG-10 | Szenarien TIME-5 und HIDE-* |
| S45 | B7 | Story-Tools, Mysteries, Plot-Hintergrundprompts, Lorebooks, Ortsbearbeitung | FP-024, FP-074, FP-075, FP-093, FP-094, FP-105 | Tests |
| S46 | B7 | Bilder: Provider-Route, Jobs, Upload, Porträts | FP-049, FP-130, FP-131, FP-133, FP-086, FP-050 | Upload-Fehlerfälle; ohne Provider sauber deaktiviert |
| S47 | F7 | Story-Tools, Beziehungsgraph, Lorebooks, Spielleitermodus, Slash-Befehle; **Übertrag (2026-10-18):** Debug-Ansicht für verworfene KI-Vorschläge; Story-Teleport; KI-Generierung von Fahrzeugen und Fahrzeug-Regionen; **Übertrag (2026-10-19, aus S39):** Kontextmenü der Karte und Ausgänge per Ziehen anlegen (FP-066; dieselben Aktionen gibt es seit dem Nachtrag F6 in der Kartenliste) | FP-145, FP-147, FP-154, FP-050, FP-160–162 | E2E und axe |
| S48 | F7 | Bilder-UI, Tooltips, Export, Statistikseite, optionaler Ton; **Übertrag (2026-10-18):** Lightbox (FP-156); Bildjobs überstehen einen Neustart | FP-130–133 (UI), FP-157–159 | E2E |

### Abschluss

| Session | Roadmap | Inhalt | Features | Ergebnis / Abnahme |
|---|---|---|---|---|
| S49 | B8 | Arbeitsliste B8 (Backend-Lücken B8-01–B8-09, Entscheidungen B8-10–B8-16), dann Härtung: Security-Review, Secrets-Scan, Pfad-Fuzzing, Performance, Paritätsabgleich. **Vorgezogen** direkt nach B7 (Nutzer, 2026-10-14) | SEC-01–06; FP-028, FP-068, FP-070, FP-081, FP-130, FP-162 | Keine High- oder Critical-Funde; kein `PLANNED` mehr für P0 bis P2 im Backend-Anteil (UI-Reste → F-Sessions) |
| S50 | F8 | Qualität Frontend: axe auf allen Routen, Responsivität, deutsche Übersetzung vollständig, Performance; **Übertrag (2026-10-18):** `awaiting_input` mit Code statt englischem Text (Backend) und übersetzt; Kampagne umbenennen (UI für `PATCH`); ~~Papierkorb leeren~~ entfällt (Entscheidung des Nutzers, 2026-10-19: der Nutzer leert `DATA_DIR/trash` selbst, die App löscht nie endgültig); Abbruch von `…/move` mit `progress_id`; Wurfkarten älterer Züge (Backend: Zugliste); Verlauf virtualisieren, falls die Messung es verlangt. Diese Überträge gehören ausdrücklich zu S50, trotz „keine neuen Features“ (Entscheidung des Nutzers, 2026-10-19). Lighthouse als Dev-Abhängigkeit erlaubt (ebenso) | – | Abnahmekriterien F8 |
| S51 | I (2) | Finale Integration: komplette E2E-Suite, Smoke mit echter KI (Freigabe), Backup und Restore real, Abnahme nach Auftrag §15; **Übertrag (2026-10-18):** Provider-Smoke der B6/B7-Prompts und der Bilder (eigene Freigabe); vorher **Entscheidung** zum Tempo des Testmodells (Reasoning drosseln, anderes Modell oder kleinere Aufrufe) | – | README-Status „lauffähig“ mit Testergebnissen |

### Nach der Parität (optional, neue Funktionen)

Diese Sessions gibt es nur nach eigener Entscheidung des Nutzers.

| Session | Inhalt | Features |
|---|---|---|
| S52 | Undo des letzten Zuges über Snapshots | NF-02 |
| S53 | Initiative und explizite Kampfrunden | NF-01 |
| S54 | Spieler-Journal und Chronik | NF-03 |
| S55 | Versteckte Gegenstände und Ausgänge mit Entdeckungsprobe | NF-05 |

## Hinweise zur Reihenfolge

- **Docker kommt früher (S21) als in der ursprünglichen Roadmap (Phase I am Ende).** So ist das Spiel ab dem ersten Browser-Stand per `docker compose up` startbar. S51 ist die finale Integration.
- **Backend und Frontend wechseln sich pro System ab.** Jedes System ist kurz nach seiner Backend-Session auch sichtbar.
- **Die Lebendige Welt (S40–S42) kommt nach den großen Systemen**, weil sie auf Zeit, Bewegung, Party, Fraktionen, Handel und Quests aufbaut.
