# Backlog – offene Punkte nach der Parität

> Sammelstelle für alles, was bewusst vereinfacht, verschoben oder nur angesprochen wurde und in **späteren Iterationen** (nach S51) umgesetzt werden kann. Angelegt 2026-10-20 (nach S21), ergänzt nach S51 (alle `ponytail:`-Kommentare, große Dateien, CI, Monitoring, FP-163, FP-165).
> Paritätsstatus steht weiterhin nur in [feature-parity.md](feature-parity.md); hier stehen Verweise, keine Kopien.

**Regeln**

- IDs `BL-xx` sind stabil, werden nie umnummeriert. Erledigte Punkte bleiben stehen mit Status `DONE (Datum, Session/Commit)` oder `DROPPED (Grund)`.
- Jeder Punkt nennt seine Quelle (`Datei:Zeile`, Doku-Abschnitt oder Entscheidung).
- Neue Funktionen bekommen beim Umsetzen eine NF-ID in `feature-parity.md`; Paritätslücken eine FP-Zeile.
- Wer in einer Session etwas bewusst vereinfacht (`ponytail:`-Kommentar) oder verschiebt, trägt es hier ein, nicht nur im Code.
- Umsetzung nur mit Freigabe des Nutzers (AGENTS.md §2); ein Punkt hier ist keine Freigabe.

Status: `OPEN`, `DONE`, `DROPPED`. Aufwand grob: S (Stunden), M (eine Session), L (mehrere Sessions).

## 1. Technische Verbesserungen (bewusste Vereinfachungen)

| ID | Punkt | Quelle | Wann nötig | Aufwand | Status |
|---|---|---|---|---|---|
| BL-01 | `GET …/turns` (`TurnLog.recent`) liest bei jedem Aufruf alle Zugdateien; Index oder Rückwärtslesen der neuesten Dateien | `backend/app/application/turn_service.py:351` | Kampagnen mit Tausenden Zügen | S | OPEN |
| BL-02 | `state.json` und `campaign.json` sind zwei atomare Schreibvorgänge; ein Absturz dazwischen lässt die alte Versionsnummer stehen (kein Datenverlust) | `backend/app/persistence/repository.py:209` | sobald es einmal auftritt; sonst mit SQL (Architektur §8.5) | M | OPEN |
| BL-03 | Locks nur im Prozess, genau ein Backend-Prozess angenommen | `repository.py:94`, `campaign_service.py:375`, Architektur §8.2 | mehrere Worker oder Instanzen | M | OPEN |
| BL-04 | Eine tiefe Kopie des Zustands pro Vorschlag | `backend/app/ai/proposals.py:781` | große Spielstände, messbar langsamer Zug | S | OPEN |
| BL-05 | Log-Redaktion durchsucht `os.environ` pro Logzeile | `backend/app/core/logging.py:36` | hohes Logvolumen | S | OPEN |
| BL-06 | Größenlimit nur über angegebene `Content-Length`; ein Körper ohne Länge (chunked) wird ganz gelesen (nginx begrenzt im Docker-Betrieb auf 16 MiB) | `backend/app/main.py:132` | Betrieb ohne Proxy | S | OPEN |
| BL-07 | Retry-Zählung nimmt an, dass alle Retries verbraucht wurden (LiteLLM meldet sie nicht) | `backend/app/ai/gateway.py:578` | genaue Kostenstatistik | S | OPEN |
| BL-08 | Prompt-Debuglog: eine Datei pro UTC-Tag, ohne Größengrenze (nur bei `AI_DEBUG_LOG_PROMPTS=true`) | `backend/app/ai/gateway.py:483` | längeres Debuggen | S | OPEN |
| BL-09 | Bild-Upload prüft Signatur und Struktur, dekodiert nicht neu (Pillow wäre stärker, neue Abhängigkeit) | `backend/app/persistence/images.py:22` | Bilder aus fremden Quellen | S | OPEN |
| BL-10 | Fertige Züge halten ihre Events für späte Abonnenten im Speicher (max. 100) | `turn_service.py:444` | Speicherverbrauch bei langen Sitzungen | S | OPEN |
| BL-11 | Ein auf Eingabe wartender Zug hält das Kampagnen-Lock bis zu 15 min | `turn_service.py:91` | parallele Aktionen in derselben Kampagne | M | OPEN |
| BL-12 | Ereignisse während einer Reise werden bei der Ankunft ohne Zugbudget aufgelöst (nur `max_event_resolutions` begrenzt) | `campaign_service.py:1061` | Kostenkontrolle bei langen Reisen | S | OPEN |
| BL-13 | Würfelsyntax ohne Reroll, Exploding, Vorteil (Legacy hatte sie auch nicht) | `backend/app/domain/rules/dice.py:60` | eine Vorlage braucht sie | S | OPEN |
| BL-14 | Bedürfnisleisten: `relative_to_level` nicht umgesetzt (in keiner mitgelieferten Leiste aktiv) | `backend/app/domain/characters/needs.py:158`, `docs/rules.md:159` | eigene Leisten mit Level-Bezug | S | OPEN |
| BL-15 | Verlauf rendert alle geladenen Einträge (200), nicht virtualisiert | `frontend/src/features/adventure/StoryLog.tsx:32`, Roadmap F8 | gemessen langsamer Verlauf | M | OPEN |
| BL-16 | Smoke-Tests pausieren fest 4 s statt `Retry-After` zu lesen | `backend/tests/smoke/test_external_ai.py:43` | Rate-Limits beim Provider | S | OPEN |
| BL-17 | JSON-Logs mit Healthcheck-Anfragen alle 30 s (eine Zeile je Prüfung) | `compose.yaml`, `app/main.py` Request-Log | Logvolumen stört | S | OPEN |
| BL-18 | Compose nur unter macOS getestet (Linux: `extra_hosts` mit `host-gateway`, ARM/x86) | Roadmap I „Risiken“, S21 | Betrieb unter Linux | S | OPEN |
| BL-19 | Neustart-Persistenz ist per Befehl geprüft, nicht als automatischer E2E-Test gegen Docker | progress S21 | CI gegen Docker | S | OPEN |
| BL-54 | Kontingent wichtiger NPCs zählt nach aktuellem Aufenthaltsort; wer weggewandert ist, gibt einen Platz frei (keine Heimatregion) | `backend/app/ai/proposals.py:1388` | Regionen füllen sich sichtbar mit wichtigen NPCs | S | OPEN |
| BL-55 | Listen mit Index als React-Key (Zeilen ohne eigenen Zustand) | `frontend/src/design/forms/ListEditor.tsx:28`, `frontend/src/features/character/ValueTable.tsx:73`, `frontend/src/features/items/WorkbenchDialog.tsx:82` | Zeilen bekommen eigenen Zustand oder werden umsortiert | S | OPEN |
| BL-56 | Unbekannte künftige Fehlercodes fallen auf den englischen `title` zurück statt auf einen übersetzten Text | `frontend/src/api/client.ts:67`, `frontend/src/features/adventure/useTurn.ts:70` | das Backend führt neue Fehlercodes ein | S | OPEN |
| BL-57 | Test-Fixtures bilden nur die gelesenen Felder ab (Akteur, Ort, Slots, Weltprofil, Kampagnenregeln) | `frontend/src/test/renderApp.tsx:46`, `:107`, `frontend/src/features/world-profiles/WorldProfiles.test.tsx:23`, `frontend/src/features/rules/RulesPage.test.tsx:9`, `frontend/src/features/new-game/NewGamePage.test.tsx:31` | eine Komponente liest weitere Felder; ggf. Fixtures aus `openapi.json` erzeugen | S | OPEN |
| BL-58 | Fünf Quelldateien über der 800-Zeilen-Grenze: `commands.py` (1706), `proposals.py` (1627), `campaign_service.py` (1139), `turn_service.py` (1136), `api/v1/campaigns.py` (925); nach Fachbereich aufteilen, ohne Verhalten zu ändern | `backend/app/domain/commands.py`, `backend/app/ai/proposals.py`, `backend/app/application/campaign_service.py`, `backend/app/application/turn_service.py`, `backend/app/api/v1/campaigns.py` (Stand S51) | Wartbarkeit, Reviews, parallele Arbeit | M | OPEN |
| BL-59 | Keine CI: Backend-, Frontend- und E2E-Suite laufen nur lokal (Push auf `main` ohne automatische Prüfung); ein Vitest-Zeitwackler unter Last (S51, einmal 277/278) | Abschluss S51 | vor weiterer Arbeit auf `main`, mehrere Beitragende | M | OPEN |
| BL-60 | Kein Monitoring: nur JSON-Logs; keine Metriken (Zuglatenz, KI-Fehlerquote, Reparaturen pro Aufruf, Kosten), kein Alerting | Abschluss S51, Architektur §11 | Betrieb über längere Zeit oder für mehrere Nutzer | M | OPEN |

## 2. Neue Funktionen (nicht im Altprojekt)

| ID | Punkt | Quelle | Aufwand | Status |
|---|---|---|---|---|
| BL-20 | **Gerüchtesystem** (Details §2.1): Hörensagen über Orte, Personen und Ereignisse, die der Spieler nicht selbst sah (heute nur „gesehen“ und „bei der Rückkehr gehört“). Legacy hat keins (nur Seeds der Zufallsereignisse, FP-018; Idee in `legacy/docs/ideas/gameplay_improvement_brainstorm.md:141`, „Rumor and opportunity cards“) | Roadmap F6 „Ergebnis (S42)“, progress S21 | M–L | OPEN |
| BL-21 | Initiative und explizite Kampfrunden (Details §2.1) | NF-01, Session S53 | L | OPEN |
| BL-22 | Undo des letzten Zuges über Snapshots (Details §2.1) | NF-02, Session S52 | M | OPEN |
| BL-23 | Spieler-Journal und Chronik (Details §2.1) | NF-03, Session S54 | M | OPEN |
| BL-24 | Mechanische Fähigkeiten (Kosten, Wirkung) | NF-04 | L | OPEN |
| BL-25 | Versteckte Gegenstände, Kulissen und Ausgänge mit Entdeckungsprobe (Details §2.1) | NF-05, FP-078, Session S55 | M | OPEN |
| BL-26 | Szenenillustration als Kernfeature | NF-07 | M | OPEN |
| BL-27 | Benutzerkonten und Authentifizierung (vorbereitet: `owner_id`, `current_user()`) | NF-08, Architektur §15 | L | OPEN |
| BL-28 | SQL-Persistenz (`CampaignRepository` vorbereitet) | Architektur §8.5 | L | OPEN |

### 2.1 Details: was es schon gibt und was gemeint ist

Stand 2026-10-20. Die Sessions S52–S55 stehen in [roadmap/sessions.md](roadmap/sessions.md) („Nach der Parität“) und gibt es nur nach eigener Entscheidung des Nutzers.

**BL-20 Gerüchtesystem**
- *Vorhanden:* Seite „Neuigkeiten“ (S42, `GET …/world-news`): was der Spieler **gesehen** hat (NPCs kommen und gehen) und was er **bei der Rückkehr gehört** hat (Berichte über Offscreen-Ereignisse an diesem Ort). Zufallsereignisse mit Gerüchte-Seeds (FP-018).
- *Fehlt:* Hörensagen über Orte, Personen und Ereignisse, die der Spieler nie selbst erlebt hat, z. B. von NPCs in Gasthäusern, gegen Bezahlung oder als Aufhänger für Quests.
- *Offene Fragen:* Woher kommen Gerüchte (Offscreen-Ereignisse, Fraktionen, Mysterien, Plotnotizen)? Dürfen sie falsch sein? Wie wird verhindert, dass dasselbe Gerücht ständig wiederkehrt? Eigene Seite oder Teil der Neuigkeiten? Kosten (KI-Aufrufe)?

**BL-21 Initiative und Kampfrunden (NF-01, S53)**
- *Vorhanden (FP-095–FP-097):* Kampf nach Regeln (Trefferwurf, Schaden, Verteidigung, Flächenangriffe), Kampfstatus `in_combat`, nach dem Spielerzug handeln feindliche NPCs je höchstens einmal (`backend/app/application/npc_turns.py`). Das ist faktisch eine Runde „Spieler, dann Gegner“. Die KI entscheidet, ob ein Kampf beginnt und welche NPCs handeln (wie im Altprojekt).
- *Fehlt:* Initiativewurf, der die Reihenfolge festlegt (ein schneller Gegner kann vor dem Spieler handeln); explizites Rundenmodell mit Rundenzähler und fester Zugfolge, unabhängig von der KI-Auswahl; Anzeige der Reihenfolge in der UI.
- *Offene Fragen:* Welches Attribut bzw. welcher Skill bestimmt die Initiative? Handeln Verbündete (Gruppe) eigenständig in der Reihenfolge? Was passiert mit Aktionen, die länger als eine Runde dauern? Bleibt die KI für die Wahl der NPC-Aktion zuständig?

**BL-22 Undo des letzten Zuges (NF-02, S52)**
- *Vorhanden:* ein Autosave-Snapshot vor jedem Zug (FP-101, `backend/app/application/turn_service.py:867`, rotierend, Standard: die letzten 20), Wiederherstellen eines Snapshots (`POST …/snapshots/{sid}/restore`, Seite „Spielstände“), vorher automatisch `pre-restore`.
- *Fehlt:* ein Knopf „letzten Zug rückgängig“ in der Abenteuer-Ansicht, der genau den letzten Zug samt Verlauf, Würfen und Hintergrundjobs zurücknimmt, ohne den Umweg über die Snapshot-Liste. Idee im Altprojekt: `legacy/docs/ideas/delta_undo_implementation_plan.md` (nicht umgesetzt).
- *Offene Fragen:* Nur der letzte Zug oder mehrere? Was ist mit bereits gelaufenen Hintergrundjobs und KI-Kosten? Ist Undo im normalen Modus erlaubt oder nur im Spielleitermodus (Schummelschutz)?

**BL-23 Spieler-Journal und Chronik (NF-03, S54)**
- *Vorhanden:* Story-Tools (Einträge mit Filter, Szenenzusammenfassungen, geplante Ereignisse; Mysterien und Plotnotizen nur im Spielleitermodus), Export als Markdown/JSON, Quest-Seite, Neuigkeiten, Statistik. Das sind Werkzeuge und Rohdaten, keine lesbare Erzählung für den Spieler.
- *Gemeint (bisher nur grob in Vision §10 und NF-03):* eine **spoilerfreie Spieler-Ansicht** zum Wiedereinsteigen: die bisherige Geschichte in Kapiteln (aus den Szenenzusammenfassungen), besuchte Orte, getroffene Personen, erledigte und offene Quests, Entdeckungen, gelernte Fähigkeiten und Zauber.
- *Offene Fragen (vor S54 zu entscheiden):* Was genau gehört hinein, und worin unterscheidet es sich von Story-Tools und Export? Automatisch erzeugt oder vom Spieler ergänzbar (eigene Notizen)? Braucht es zusätzliche KI-Aufrufe (z. B. Kapitelzusammenfassungen) oder nur vorhandene Daten?

**BL-25 Versteckte Gegenstände, Kulissen und Ausgänge (NF-05, FP-078, S55)**
- *Vorhanden (FP-052, S44):* nur versteckte **Figuren**: automatische Wahrnehmungsprobe beim ersten gemeinsamen Ort, Suchen, Aufdecken durch Angriff (`backend/app/domain/hiding.py`, Szenarien HIDE-1 bis HIDE-8).
- *Fehlt:* versteckte **Gegenstände, Kulissen und Ausgänge** (geheime Tür, verborgene Truhe). Im Altprojekt nur geplant, nicht gebaut: `legacy/docs/superpowers/plans/2026-09-12-hidden-things-exits-first-entry-discovery.md` (Schwierigkeit als Stufe statt fester DC, eine automatische Probe beim ersten Betreten, Aufdecken durch spätere Erzählung, jeder Ort behält einen sichtbaren Ausgang).
- *Offene Fragen:* Plan aus dem Altprojekt übernehmen oder anpassen? Erneute Probe bei späterem Suchen? Wie viel erzeugt die KI bei der Ortsgenerierung versteckt?

## 3. Verschobene Originalfunktionen (DEFERRED in der Paritätstabelle)

Begründungen stehen in [feature-parity.md](feature-parity.md); hier nur zum Wiederfinden.

| ID | Funktion | Aufwand | Status |
|---|---|---|---|
| BL-30 | FP-011 Präfix `\` (Prompt ohne Kontext; braucht einen Debug-Modus) | S | OPEN |
| BL-31 | FP-077 Regionsgeheimnisse | M | OPEN |
| BL-32 | FP-085 KI-Itemsuche und Item-Kombinierer | M | OPEN |
| BL-33 | FP-103 Start mit zuletzt gespielter Kampagne (statt `--load-game`) | S | OPEN |
| BL-34 | FP-118 Multimodal/Vision („Take me there“) | M | OPEN |
| BL-35 | FP-122 TinyBrain (gestufte Prompts für kleine Modelle) | L | OPEN |
| BL-36 | FP-123 LiveDeslop (Logprob-Rewind) | L | OPEN |
| BL-37 | FP-124 OAuth-Refresh-Token am Provider | S | OPEN |
| BL-38 | FP-132 Bildvarianten nach Jahreszeit, Wetter, Licht | M | OPEN |
| BL-39 | FP-134 ComfyUI-Workflows und Presets | M | OPEN |
| BL-61 | FP-163 Wartung mit KI (Plot-Zusammenfassung und -Erweiterung, Ton-Bewertung, Mystery-Auflösung, fehlende Reisezeiten und Skills nachtragen) | M | OPEN |
| BL-62 | FP-165 Datenreparatur und Debug (Wege reparieren, verwaiste Orte, Regex-Ersetzen); heute ersetzt durch Invarianten und Validierung beim Laden | M | OPEN |

## 4. Komfort und Oberfläche (aus „Bekannte Einschränkungen“)

| ID | Punkt | Quelle | Aufwand | Status |
|---|---|---|---|---|
| BL-40 | Handelsdialog zeigt keine eigenen Summen, nur Stückpreise und die Abrechnung des Backends | README „Bekannte Einschränkungen“ | S | OPEN |
| BL-41 | Tooltips nur an Namen in der Szene, nicht im Erzähltext | README | M | OPEN |
| BL-42 | Wurfkarten nur für die letzten 50 Züge; Züge vor S50 ohne Verknüpfung | README, Roadmap F8 | S | OPEN |
| BL-43 | Neue NPCs aus einem Zug sind zunächst schlicht, Werte nur per Hintergrundjob | README | M | OPEN |
| BL-44 | LCP mobil (simuliertes 4G) 3,3 s über dem Budget von 2,5 s (Entscheidung: nur berichtet) | README, Roadmap F8 | M | OPEN |
| BL-45 | Papierkorb wird nie geleert (Entscheidung 2026-10-19: Nutzer leert selbst); ggf. UI zum Leeren | README | S | OPEN |
| BL-46 | Fahrzeug-Generierung ohne eigene UI (nur über die Regionsgenerierung) | progress S47 | S | OPEN |

## 5. Offene Prüfungen und Nutzeraktionen

| ID | Punkt | Quelle | Status |
|---|---|---|---|
| BL-50 | Bild-Smoke mit echtem Bild-Provider (eigene Freigabe; Provider fehlt noch) | Entscheidung 2026-10-20 | OPEN |
| BL-51 | Tempo und Zuverlässigkeit des Testmodells `z-ai/glm-5.3-flash` (neues Spiel 26 min, Zug 5 min; S51: kein neues Spiel gestartet). Nutzeraktion: `nvidia/nemotron-3-ultra-550b-a55b` an erste Stelle in `AI_PROVIDERS` (in S51 grün: neues Spiel 270 s) | Entscheidung 2026-10-20, `ai-provider-notes.md` (S51) | OPEN |
| BL-52 | NVIDIA-Key rotieren (Nutzer) | progress | OPEN |
| BL-53 | Volume `ai_rpg_data` enthält die Smoke-Kampagne „Valley Days“ aus S51 (dazu ihre Kopie im Papierkorb); die 47 Testkampagnen aus S21 sind nicht mehr darin. Vor echtem Spielen ggf. löschen | progress S21, S51 | OPEN |
