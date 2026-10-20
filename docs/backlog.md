# Backlog – offene Punkte nach der Parität

> Sammelstelle für alles, was bewusst vereinfacht, verschoben oder nur angesprochen wurde und in **späteren Iterationen** (nach S51) umgesetzt werden kann. Angelegt 2026-10-20 (nach S21).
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

## 2. Neue Funktionen (nicht im Altprojekt)

| ID | Punkt | Quelle | Aufwand | Status |
|---|---|---|---|---|
| BL-20 | **Gerüchtesystem:** Hörensagen über Orte, Personen und Ereignisse, die der Spieler nicht selbst sah (heute nur „gesehen“ und „bei der Rückkehr gehört“). Legacy hat keins (nur Seeds der Zufallsereignisse, FP-018; Idee in `legacy/docs/ideas/gameplay_improvement_brainstorm.md:141`, „Rumor and opportunity cards“) | Roadmap F6 „Ergebnis (S42)“, progress S21 | M–L | OPEN |
| BL-21 | Initiative und explizite Kampfrunden | NF-01 | L | OPEN |
| BL-22 | Undo des letzten Zuges über Snapshots | NF-02 | M | OPEN |
| BL-23 | Spieler-Journal und Chronik | NF-03 | M | OPEN |
| BL-24 | Mechanische Fähigkeiten (Kosten, Wirkung) | NF-04 | L | OPEN |
| BL-25 | Versteckte Gegenstände und Ausgänge mit Entdeckungsprobe | NF-05, FP-078 | M | OPEN |
| BL-26 | Szenenillustration als Kernfeature | NF-07 | M | OPEN |
| BL-27 | Benutzerkonten und Authentifizierung (vorbereitet: `owner_id`, `current_user()`) | NF-08, Architektur §15 | L | OPEN |
| BL-28 | SQL-Persistenz (`CampaignRepository` vorbereitet) | Architektur §8.5 | L | OPEN |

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
| BL-51 | Tempo des Testmodells (neues Spiel 26 min, Zug 5 min): Reasoning drosseln, anderes Modell oder kleinere Aufrufe | Entscheidung 2026-10-20: vorerst so | OPEN |
| BL-52 | NVIDIA-Key rotieren (Nutzer) | progress | OPEN |
| BL-53 | Volume `ai_rpg_data` enthält 47 Testkampagnen aus der Backup-Probe (S21); vor echtem Spielen löschen | progress S21 | OPEN |
