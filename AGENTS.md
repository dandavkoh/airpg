# AGENTS.md – Projektregeln (gilt für alle Arbeiten in diesem Repository)

> Dieses Dokument richtet sich an Menschen und KI-Agenten gleichermaßen. Bereichsregeln: [backend/AGENTS.md](backend/AGENTS.md), [frontend/AGENTS.md](frontend/AGENTS.md).
> Das Altprojekt unter `legacy/` hat eigene Regeln (`legacy/AGENTS.md`). Sie gelten **nur** für Arbeiten am Altprojekt, und das Altprojekt wird in dieser Migration nicht verändert.

## 1. Produktvision (Kurzfassung)

Ein Solo-Tabletop-Rollenspiel mit KI-Spielleitung. Es spielt in beliebigen Welten, nutzt echte Regeln und echte Würfel und hat einen dauerhaften Weltzustand. Das Ziel ist die vollständige Funktionsparität mit `legacy/`, mit Ausnahme von Plugins und Mods, dazu bessere Architektur, Sicherheit und Benutzerführung.

Details: [docs/vision.md](docs/vision.md).

## 2. Arbeitsphasen und Freigabe

| Phase | Inhalt | Stand |
|---|---|---|
| 0 | Bestandsaufnahme | abgeschlossen 2026-10-11 |
| 1 | Architektur und Planung (diese Dokumente); Entscheidungen E-02, E-04 und F-01 bis F-04 eingearbeitet (2026-10-11) | freigegeben mit dem Start von S01 (2026-10-11) |
| 2+ | Umsetzung gemäß [Backend-Roadmap](docs/roadmap/backend.md) (B0–B8) und [Frontend-Roadmap](docs/roadmap/frontend.md) (F0–F8), danach Integration (I) | begonnen: B0–B8 (S01–S14, S22–S41, S43–S46, S49) und F0–F8 (S15–S20, S24, S26, S28, S31, S33, S37, S39, S42, S47, S48, S50) abgeschlossen; I1 (S21) und I2 (S51) abgeschlossen: lauffähig (Docker), abgenommen, Stand 2026-10-20 |

**Verbindliche Regeln zur Freigabe:**

- Mit der Implementierung (Code in `backend/`, `frontend/`, Docker-Dateien) wird erst begonnen, wenn der Nutzer die Planung **ausdrücklich** freigegeben hat. Beispiel: „Planung freigegeben. Starte mit Phase 2.“
- Rückfragen, Lob oder Bitten um Erläuterung sind **keine** Freigabe.
- Eine Freigabe gilt nur für den freigegebenen Umfang. Wesentliche Änderungen des Umfangs, neue Abhängigkeiten außerhalb der Architektur oder Abweichungen von der Roadmap bedeuten: anhalten und fragen.
- Phase **B4** (externe KI-Aufrufe) braucht eine **eigene** ausdrückliche Freigabe. Dasselbe gilt für jeden Test, der echte Provider-Aufrufe auslöst.
- **Sessions:** Die Umsetzung läuft in Sessions gemäß [docs/roadmap/sessions.md](docs/roadmap/sessions.md), eine Claude-Sitzung pro Session. Ein Startprompt, der eine Session nennt („Führe Session Sxx aus“), gilt nach der Freigabe der Planung als Freigabe genau dieser Session. Am Ende jeder Session wird [docs/progress.md](docs/progress.md) fortgeschrieben, dann hält die Sitzung an. Commits legt der Nutzer an.
- Subagents dürfen den Freigabestopp nicht umgehen. Ihre Ergebnisse werden kritisch geprüft, bevor sie übernommen werden.

## 3. Zielarchitektur (Kurzfassung)

- **Backend** (`backend/`): Python 3.12, FastAPI, Pydantic v2, LiteLLM, Jinja2-Prompts und dateibasierte JSON-Persistenz. Schichten: `api → application → domain`, dazu `ai` und `persistence`. Das Backend ist **autoritativ** für jeden Spielzustand.
- **Frontend** (`frontend/`): React, TypeScript, Vite, Tailwind CSS, TanStack Query. Es stellt dar und erfasst, es entscheidet nichts.
- **Docker**: zwei Container (`backend`, `frontend`/nginx), ein Volume für `/data`.

Details: [docs/architecture.md](docs/architecture.md).

## 4. Das Altprojekt ist die Wahrheit

- Funktionen, Regeln und Datenstrukturen werden aus `legacy/` **abgeleitet**, nicht erfunden.
- Behauptungen über das Altprojekt tragen eine Quellreferenz (`Datei:Zeile` oder `Datei` plus Symbol) und eine der Markierungen BELEGT, VERMUTET, FEHLT, UNBEKANNT oder VERIFIZIERT.
- Ein vorhandener Code ist kein Beweis für korrektes Verhalten. Ein vorhandener Test ist kein Beweis für einen bestandenen Test.
- `legacy/` ist **schreibgeschützt**: nicht ändern, nicht formatieren, kein `npm install` darin. Für Testläufe wird eine Kopie außerhalb des Repositorys angelegt.

## 5. Feature-Parität

- Das zentrale Dokument ist [docs/feature-parity.md](docs/feature-parity.md).
- Die IDs sind stabil:
  - `FP-xxx`: Originalfunktion
  - `TI-xx`: technische Verbesserung
  - `NF-xx`: neue Funktion
  - `EX-xx`: ausgeschlossen
  - `BUG-xx`: Legacy-Fehler
- IDs werden nie umnummeriert. Wegfallende Einträge bleiben stehen und werden als solche markiert.
- Quellstatus und Migrationsstatus stehen in getrennten Spalten.
- `MIGRATED` erst setzen, wenn ein grüner Test mit der ID existiert: pytest-Marker `feature("FP-xxx")` bzw. `[FP-xxx]` im Testtitel.
- Neue Funktionen nie als Originalfunktionen ausgeben.
- Plugins und Mods sind ausgeschlossen (EX-01). Angrenzende Kernfunktionen werden einzeln entschieden und begründet. Bereits entschieden: Bedürfnisleisten sowie Module, Implantate und Zauber (FP-180 bis FP-182) sind Kern, aber ohne Plugin-API.

## 6. Testpflichten

- Jede Änderung an Regeln, Zustand, Persistenz, API oder KI-Verarbeitung braucht Tests, die vor dem Abschluss **ausgeführt und grün** sind.
- Tests laufen **offline**: Für die KI gibt es nur den Fake-Provider und gemockten Transport.
- Externe Smoke-Tests:
  - Marker `external_ai`;
  - laufen nur mit `RUN_EXTERNAL_AI_TESTS=1` und einem in `AI_PROVIDERS` konfigurierten Provider;
  - nur nach Freigabe.
- Fehlgeschlagene oder übersprungene Tests werden mit Grund dokumentiert, nicht verschwiegen.
- Keine Tests, die Quelltext per String-Suche ausschneiden (Legacy-Antimuster, TI-13).
- Solange Tests einer Phase rot sind, wird keine neue Folgereihe von Änderungen begonnen.

## 7. Sicherheitsanforderungen

- **Secrets** kommen ausschließlich aus Umgebungsvariablen des Backends, lokal aus `.env` (über `.gitignore` ausgeschlossen).
- Secrets erscheinen **nie** in:
  - Code, Dokumentation, Tests, Fixtures oder Commit-Nachrichten;
  - Screenshots oder Docker-Images;
  - Logs, API-Antworten oder Fehlermeldungen;
  - dem Frontend-Bundle oder `VITE_*`-Variablen.
- **Keine Prozessausführung** aus Anfragen oder Konfiguration. Keine Plugin- oder Code-Ladefunktion.
- **Dateipfade** werden nur aus `DATA_DIR` und validierten IDs gebildet. Path Traversal wird getestet abgewehrt.
- **Netzwerk:** Der Standard-Bind ist `127.0.0.1`. Die Anwendung ist für lokale Einzelnutzung gedacht, bis Authentifizierung existiert.
- **API-Keys** stehen ausschließlich in der lokalen `.env`, und zwar im Feld `api_key` des jeweiligen Eintrags in `AI_PROVIDERS` (keine Key-Variablen pro Anbieter, keine Sonderregeln für Provider). Der aktuelle OpenRouter-Key ist ein Dev-Key und dort bewusst eingetragen (Entscheidung des Nutzers, 2026-10-11). Keys, die außerhalb von `.env` auftauchen (Code, Doku, Logs, Commits), werden sofort entfernt.

## 8. Umgang mit bestehenden Daten

- Keine Nutzerdaten, Spielstände, Welten, Charaktere oder Profile löschen oder überschreiben.
- Löschen in der neuen Anwendung bedeutet: in `/data/trash` verschieben.
- Vor jeder Migration wird ein Snapshot angelegt.
- Legacy-Spielstände aus `legacy/` werden nur lesend als Testkorpus genutzt. Ein Hash-Vergleich im Test prüft, dass die Quelle unverändert bleibt.
- Unklar, ob eine Datei Nutzerdaten enthält? Dann gilt sie als schützenswert.
- Keine destruktiven Git-Befehle (`reset --hard`, `clean -fd`, Force-Push) ohne ausdrückliche Erlaubnis. Fremde, nicht committete Änderungen werden respektiert.
- Spielstandformate ändern sich nur mit `schema_version`, Migration und Test.

## 9. Umgang mit KI

- Alle KI-Aufrufe laufen über das Backend (`app/ai/gateway.py`).
- KI-Ausgaben sind **nicht vertrauenswürdige Eingaben**. Sie werden in dieser Reihenfolge verarbeitet: parsen → Schema prüfen → Fachregeln prüfen → in Commands übersetzen → atomar anwenden → persistieren. Fehler werden nachvollziehbar protokolliert.
- Die KI berechnet keine Würfe, DCs, Mengen, Zeit oder XP. Sie schlägt nur vor.
- Kernlogik setzt keine Modellfähigkeit voraus (Tool-Calls, JSON-Mode, Vision, Logprobs). Fähigkeiten werden geprüft (`litellm.supports_*`) oder per Smoke-Test bestätigt, sonst gelten sie als unbestätigt.
- Retries sind begrenzt, nie nach einem Commit, und das Aufrufbudget pro Zug wird eingehalten.
- Kosten beachten: Keine automatischen kostenpflichtigen Aufrufe ohne Budget; Hintergrundprompts sind abschaltbar.

## 10. KI-Anbieter: alle erlaubt, keine Prozessverwaltung

Entscheidung E-02 vom 2026-10-11: Das frühere „Verbot lokaler Inferenz“ war ein Versehen.

- **Alle Anbieter sind erlaubt**, die LiteLLM per HTTP ansprechen kann. Das gilt für externe Anbieter (OpenRouter u. a.) ebenso wie für selbstgehostete (Ollama, vLLM, llama.cpp-Server, LM Studio …).
- Die Anwendung **startet, lädt oder verwaltet keine Modelle oder Prozesse**. Selbstgehostete Server laufen separat. Ausgeschlossen bleiben deshalb der llama.cpp-Router und die Prozessverwaltung (FP-121) sowie die CLI-Bridges (FP-120). Grund ist die Sicherheit, nicht der Anbieter.
- Kernlogik setzt keine Modellgröße und keine Fähigkeit voraus. Kleine selbstgehostete Modelle müssen mit Reparatur-Retries und kleinen Schemas umgehen können.

## 10a. Sprache und Lokalisierung (Entscheidung F-04)

- Die **UI-Sprache** ist standardmäßig Englisch, Deutsch kommt über i18n. Es gibt keine fest eingebauten UI-Texte im Code.
- Die **Erzählsprache** ist frei pro Kampagne (BCP-47) und unabhängig von der UI-Sprache.
- **Daten, die der Code auswertet, sind sprachneutral:**
  - Zahlen als Zahlen, Dauern in Minuten;
  - Spielzeit als `{day_index, minute}`, Zeitstempel als ISO 8601 UTC;
  - englische Enum-Schlüssel, IDs statt Namen.
- Der Code parst nie lokalisierten Freitext (Datums-, Zahlen- oder Zeitangaben aus KI- oder Spielertext). Das Modell wird stattdessen gebeten, kanonische Werte zu liefern. Siehe Architektur §7.6.
- Formatierung für die Anzeige erfolgt nur im Frontend (`Intl` für echte Daten, Weltdaten für den Spielkalender).

## 11. Dokumentationspflichten

- Nach jeder Session bzw. Phase aktualisieren:
  - `docs/progress.md` (Übergabe an die nächste Sitzung);
  - README-Status;
  - `docs/feature-parity.md`;
  - die betroffene Roadmap-Phase;
  - die Architektur bei Abweichungen.
- Abweichungen von Architektur oder Roadmap werden begründet dokumentiert, bevor oder während sie umgesetzt werden, nicht danach.
- Nichts als fertig, getestet oder funktionierend bezeichnen, was nicht nachgewiesen ist:
  - „Code geschrieben“ ist nicht „fertig“;
  - „Backend startet“ ist nicht „Anwendung funktioniert“.
- Offene Fragen und bekannte Einschränkungen stehen in der README (Abschnitte „Entscheidungen“ und „Bekannte Einschränkungen“).
- Bewusste Vereinfachungen (`ponytail:`-Kommentare), verschobene Funktionen und Ideen für spätere Iterationen stehen in [docs/backlog.md](docs/backlog.md) (IDs `BL-xx`, stabil). Überträge innerhalb des Session-Plans bleiben in `progress.md`.

## 12. Arbeitsweise

- In kleinen, überprüfbaren Schritten arbeiten. Jeder Schritt läuft durch: Ziele und Akzeptanzkriterien → betroffene Features → Umsetzung → Tests → Ausführung → Doku → Paritätsstatus → Kurzbericht.
- Keine ungenutzten Abstraktionen. Die einzigen geplanten Schnittstellen mit nur einer Implementierung sind `CampaignRepository` (für SQL) und `AIGateway` (mit Fake für Tests). Beide sind in der Architektur begründet.
- Neue Abhängigkeiten nur, wenn ein konkreter Bedarf belegt ist. Die Begründung steht in der Architektur.
