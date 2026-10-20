# AGENTS.md – Projektregeln

> Gilt für Menschen und KI-Agenten gleichermaßen. Bereichsregeln: [backend/AGENTS.md](backend/AGENTS.md), [frontend/AGENTS.md](frontend/AGENTS.md). Einstieg und Befehle: [README](README.md).

## 1. Produkt

Ein Solo-Tabletop-Rollenspiel mit KI-Spielleitung. Es spielt in beliebigen Welten, nutzt echte Regeln und echte Würfel und hat einen dauerhaften Weltzustand. Details: [docs/vision.md](docs/vision.md).

## 2. Architektur (Kurzfassung)

- **Backend** (`backend/`): Python 3.12, FastAPI, Pydantic v2, LiteLLM, Jinja2-Prompts und dateibasierte JSON-Persistenz. Schichten `api → application → domain`, dazu `ai` und `persistence`. Das Backend ist **autoritativ** für jeden Spielzustand.
- **Frontend** (`frontend/`): React, TypeScript, Vite, Tailwind CSS, TanStack Query. Es stellt dar und erfasst, es entscheidet nichts.
- **Docker:** zwei Container (`backend`, `frontend`/nginx), ein Volume für `/data`.

Details: [docs/architecture.md](docs/architecture.md). Spielregeln: [docs/rules.md](docs/rules.md).

## 3. Arbeitsweise

- In kleinen, überprüfbaren Schritten: Ziel und Akzeptanzkriterien → Test → Umsetzung → Tests ausführen → Doku → Kurzbericht.
- Keine ungenutzten Abstraktionen. Die einzigen Schnittstellen mit nur einer Implementierung sind `CampaignRepository` (für SQL) und `AIGateway` (mit Fake für Tests); beide sind in der Architektur begründet.
- Neue Abhängigkeiten nur bei belegtem Bedarf; die Begründung steht in der Architektur (§3).
- Größere Änderungen am Umfang, neue Abhängigkeiten oder Abweichungen von der Architektur werden vorher mit dem Maintainer abgestimmt.
- Commits folgen Conventional Commits (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`).
- Subagents dürfen diese Regeln nicht umgehen; ihre Ergebnisse werden geprüft, bevor sie übernommen werden.

## 4. Tests

- Jede Änderung an Regeln, Zustand, Persistenz, API oder KI-Verarbeitung braucht Tests, die vor dem Abschluss **ausgeführt und grün** sind.
- Tests laufen **offline**: Für die KI gibt es nur den Fake-Provider und gemockten Transport. Netzwerkzugriffe lassen die Backend-Suite scheitern.
- Smoke-Tests gegen echte Provider: Marker `external_ai`, nur mit `RUN_EXTERNAL_AI_TESTS=1` und einem konfigurierten Provider, nur auf ausdrücklichen Wunsch (sie kosten Geld bzw. Kontingent).
- Fehlgeschlagene oder übersprungene Tests werden mit Grund genannt, nicht verschwiegen.
- Keine Tests, die Quelltext ausschneiden und ausführen (`exec`, `eval`, `getsource`); ein Wächtertest prüft das.
- Solange Tests rot sind, wird keine neue Änderungsreihe begonnen.
- Vollständige Prüfung: siehe README „Tests“.

## 5. Sicherheit

- **Secrets** kommen ausschließlich aus Umgebungsvariablen des Backends, lokal aus `.env` (gitignored).
- Secrets erscheinen **nie** in Code, Dokumentation, Tests, Fixtures, Commit-Nachrichten, Screenshots, Docker-Images, Logs, API-Antworten, Fehlermeldungen, dem Frontend-Bundle oder `VITE_*`-Variablen.
- **API-Keys** stehen nur im Feld `api_key` des jeweiligen Eintrags in `AI_PROVIDERS` (keine Key-Variablen pro Anbieter). Ein Key, der irgendwo anders auftaucht, wird sofort entfernt und rotiert.
- **Keine Prozessausführung** aus Anfragen oder Konfiguration. Keine Plugin- oder Code-Ladefunktion.
- **Dateipfade** nur aus `DATA_DIR` und validierten IDs. Path Traversal wird getestet abgewehrt.
- **Netzwerk:** Standard-Bind `127.0.0.1`. Die Anwendung ist für lokale Einzelnutzung gedacht, solange es keinen Login gibt.

## 6. Daten

- Keine Spielstände, Welten, Charaktere oder Profile löschen oder überschreiben. Löschen in der Anwendung heißt: nach `DATA_DIR/trash` verschieben.
- Vor jeder Migration wird ein Snapshot angelegt.
- Spielstandformate ändern sich nur mit neuer `schema_version`, Migration und Test.
- Unklar, ob eine Datei Nutzerdaten enthält? Dann gilt sie als schützenswert.
- Keine destruktiven Git-Befehle (`reset --hard`, `clean -fd`, Force-Push) ohne ausdrückliche Erlaubnis. Fremde, nicht committete Änderungen werden respektiert.

## 7. KI

- Alle KI-Aufrufe laufen über das Backend (`app/ai/gateway.py`).
- KI-Ausgaben sind **nicht vertrauenswürdige Eingaben**: parsen → Schema prüfen → Fachregeln prüfen → in Commands übersetzen → atomar anwenden → speichern. Fehler werden nachvollziehbar protokolliert.
- Die KI berechnet keine Würfe, DCs, Mengen, Zeit oder XP. Sie schlägt nur vor.
- Kernlogik setzt keine Modellfähigkeit voraus (Tool-Calls, JSON-Mode, Vision, Logprobs) und keine Modellgröße. Fähigkeiten werden geprüft (`litellm.supports_*`) oder per Smoke-Test bestätigt.
- Retries sind begrenzt, nie nach einem Commit, und das Aufrufbudget pro Zug wird eingehalten. Hintergrundprompts sind abschaltbar.
- **Anbieter:** alle, die LiteLLM per HTTP ansprechen kann, extern wie selbstgehostet (Ollama, vLLM, llama.cpp-Server, LM Studio …). Die Anwendung startet, lädt oder verwaltet keine Modelle oder Prozesse.

## 8. Sprache

- Die **UI-Sprache** ist standardmäßig Englisch, Deutsch kommt über i18n. Keine fest eingebauten UI-Texte im Code.
- Die **Erzählsprache** ist frei pro Kampagne (BCP-47) und unabhängig von der UI-Sprache.
- **Daten, die der Code auswertet, sind sprachneutral:** Zahlen als Zahlen, Dauern in Minuten, Spielzeit als `{day_index, minute}`, Zeitstempel ISO 8601 UTC, englische Enum-Schlüssel, IDs statt Namen.
- Der Code parst nie lokalisierten Freitext; das Modell liefert kanonische Werte (Architektur §7.6).
- Formatierung für die Anzeige erfolgt nur im Frontend.

## 9. Dokumentation

- Bei jeder Änderung aktuell halten: README (Befehle, Einschränkungen), [Architektur](docs/architecture.md) bei strukturellen Änderungen, [Regeln](docs/rules.md) bei Formeländerungen, [Datenmodell](docs/data-model.md) bei Formatänderungen, [Provider-Notizen](docs/ai-provider-notes.md) nach Messungen.
- Bewusste Vereinfachungen bekommen im Code einen `ponytail:`-Kommentar (Grenze und Upgrade-Pfad) **und** einen Eintrag im [Backlog](docs/backlog.md). Ideen und Verschobenes stehen ebenfalls dort.
- Nichts als fertig, getestet oder funktionierend bezeichnen, was nicht nachgewiesen ist: „Code geschrieben“ ist nicht „fertig“, „Backend startet“ ist nicht „Anwendung funktioniert“.
