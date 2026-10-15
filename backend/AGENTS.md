# backend/AGENTS.md – Regeln für das Backend

> **Stand 2026-10-14:** B0–B8 abgeschlossen (B8: Härtung, Paritätsabnahme, suiteweite Kanarien-Prüfung in `tests/conftest.py`, Pfad-Fuzzing `tests/api/test_path_fuzzing.py`, Performance `tests/integration/test_performance.py`). Vorhanden sind Gerüst, Domänenkern, `GameState` mit Dateipersistenz und das KI-Gateway (B4 extern bestätigt). Dazu kommen Commands und `ProposedChange`-Validierung (`ai/proposals.py`), Generierung, Kampagnen-, Welt- und Zug-API mit SSE (B5) sowie die Spielsysteme, die lebendige Welt (`domain/world/living.py`) und Hintergrundjobs (`application/background_jobs.py`, B6). B7: Spielleitermodus und Werkzeuge (`application/game_master.py`), Story-Tools und Lorebooks (`application/story_tools.py`), Fahrzeuge, Gefahr und Verstecken (`domain/world/vehicles.py`, `danger.py`, `domain/hiding.py`), Bilder (`application/images.py`, `persistence/images.py`). OpenAPI-Export: `backend/openapi.json`, neu erzeugen mit `uv run python -m tests.api.test_openapi`.
> Übergeordnete Regeln stehen in [/AGENTS.md](../AGENTS.md), die Architektur in [docs/architecture.md](../docs/architecture.md) §5, §7, §8 und §9.

## 1. Python-Konventionen

- Python 3.12, Paketverwaltung mit **uv** (`pyproject.toml` und `uv.lock` werden committet).
- `ruff` übernimmt Lint und Formatierung. `mypy` läuft für das ganze Paket `app` im Modus `--strict` (seit S01; strenger als ursprünglich geplant, untypisierte Drittbibliotheken bekommen gezielte Overrides).
- Typannotationen überall, kein `Any` in der Domäne.
- Englische Bezeichner und Docstrings. Fehlertexte der API sind auf Englisch und haben einen stabilen `code`. Die UI übersetzt über den `code` und zeigt `title` nur als Fallback.
- Kampagnentexte (Erzählung, Namen, Beschreibungen) haben die Kampagnensprache. Backend-Code erzeugt keine eigenen Spieltexte in einer festen Sprache. Vorlagen für deterministische Texte (z. B. Ergebnisgrade) liefert das Frontend per i18n.
- Async nur dort, wo I/O stattfindet (API, KI, Dateien). Die Domäne ist synchron und rein.
- Bewusste Vereinfachungen mit bekannter Grenze bekommen einen Kommentar `# ponytail: <Grenze>, <Upgrade-Pfad>`.

## 2. Modulgrenzen

```
app/api/v1/      HTTP ↔ Anwendungsdienst. Keine Regeln, kein Dateizugriff, keine KI.
app/application/ Use-Cases, Transaktionsgrenze, Lock je Kampagne, Orchestrierung.
app/domain/      Reine Fachlogik + Pydantic-Modelle. Importiert NICHT: fastapi, litellm, pathlib-I/O, os, time, random.
app/ai/          Gateway, Prompts, Ausgabe-Schemas, Proposal-Validierung, Budget.
app/persistence/ Repository, atomare Dateien, Migrationen (Legacy-Fixture-Loader nur für Tests).
app/core/        Settings, Fehler, Logging, IDs, RNG, Clock.
```

- Abhängigkeiten zeigen nach innen: `api → application → domain`. `ai` und `persistence` werden nur von `application` genutzt.
- Ein Import-Linter-Test prüft die Regel, dass `app.domain` keine verbotenen Module importiert.
- Zufall und Zeit werden in die Domäne **hineingereicht** (`Rng`, `Clock`), nie global gelesen.

## 3. API-Verträge

- Alle Routen liegen unter `/api/v1`. Jede Route hat Request- und Response-Modelle (Pydantic), `summary`, dokumentierte Statuscodes und Fehlercodes.
- Das Fehlerformat ist Problem Details mit `code` und `request_id` (Architektur §9.1). Neue Fehlercodes werden ergänzt, nie umbenannt.
- Additive Änderungen sind in v1 erlaubt. Ein Breaking Change bedeutet `/api/v2` und eine Rücksprache.
- Nach jeder API-Änderung:
  1. das OpenAPI-Schema exportieren,
  2. die Frontend-Typen neu generieren (`npm run generate:api`),
  3. beides zusammen committen.
- Zugstreaming läuft per SSE gemäß Architektur §9.3. Der Endstand ist immer per GET abrufbar.

## 4. Validierung

- Jede Eingabe an einer Vertrauensgrenze wird über Pydantic validiert. Vertrauensgrenzen sind: HTTP, KI-Ausgabe und Dateien beim Laden.
- Fachvalidierung (Referenzen, Grenzen, Invarianten) findet in der Domäne statt, nicht im Router.
- IDs entsprechen `^[a-z0-9][a-z0-9-]{0,63}$`. Freitextfelder haben Längenbegrenzungen.
- Grenzwerte für KI-Vorschläge stehen in `CampaignRules` (Architektur §7.4), nicht als Zahlen im Code verstreut.
- **Sprachneutralität (Architektur §7.6):** KI-Schemas nutzen nur JSON-Zahlen, ganzzahlige Minuten, `{day_index, minute}`, ISO 8601 UTC und englische Enum-Schlüssel. Kein Freitext-Parsing von Datum, Zeit oder Zahl. Pro Schema gibt es einen Test, der lokalisierte Werte (z. B. `"2 Stunden"`, `"1.000"`) ablehnt.
- Sprachabhängige Listen (Slopwords, Namenssperren, Tropen) werden pro Sprache aus `app/domain/defs/lang/<code>/` geladen (`defs.load_lang`, seit S36: `en`, `de`). Fehlt eine Liste, ist der Detektor aus und das wird geloggt. Englisch dient nicht als stiller Fallback.

## 5. Fehlerbehandlung

- Domänen- und Anwendungsfehler sind eigene Exception-Klassen mit `code`. Der zentrale Handler mappt sie auf HTTP.
- Kein `except Exception: pass`. Wer einen Fehler abfängt, protokolliert ihn und gibt einen definierten Fehler weiter.
- Keine stillen Fallbacks, die einen kaputten Zustand verdecken. Erlaubt sind nur dokumentierte Degradierungen, zum Beispiel „Hintergrundprompt übersprungen wegen Budget“ (wird protokolliert) oder „Bilder deaktiviert ohne Provider“.
- Ein Zug ist atomar. Jede Exception vor dem Commit lässt den gespeicherten Zustand unverändert.

## 6. Persistenz

- Zugriff erfolgt nur über `CampaignRepository` und `SettingsRepository`.
- Schreiben erfolgt nur atomar: temporäre Datei → `fsync` → `os.replace` → `fsync` des Verzeichnisses.
- Pfade werden nur aus `settings.data_dir` und validierten IDs gebildet und mit `is_relative_to` geprüft.
- Nichts wird hart gelöscht. `delete` verschiebt in `trash/`.
- Vor jeder Migration wird ein Snapshot angelegt.
- Jede Formatänderung erhöht `schema_version` und bekommt eine Migration mit Test.
- Der Legacy-Fixture-Loader liegt unter `tests/legacy_fixtures/` (nicht im Paket `app`), ist nur lesend und vergleicht in einem Test die Hashes der Quelldateien.
- Tests nutzen ausschließlich `tmp_path`. Ein Test, der außerhalb schreibt, ist ein Fehler; eine Session-Fixture in `tests/conftest.py` prüft das für das ganze Repository.
- Gespeicherter Zustand wird immer strikt gelesen (`strict=True`), damit keine lokalisierten Zahlen durchrutschen.

## 7. Tests

| Pfad | Inhalt |
|---|---|
| `tests/unit/` | Domäne und Helfer. Pro Regel: Normalfall, Grenzen, Fehlerfall. |
| `tests/integration/` | Anwendungsdienste mit `FakeGateway` und `tmp_path`-Repository; Szenario-Nachbauten. |
| `tests/api/` | HTTP über `httpx.ASGITransport` (async, `@pytest.mark.anyio`); Statuscodes, Fehlerformat, SSE, Redaktion. |
| `tests/legacy_fixtures/` | Alle 28 Legacy-Spielstände als Testkorpus für das Datenmodell (nur lesend aus `../legacy/tests/...`). |
| `tests/smoke/` | Marker `external_ai`; `skip`, außer `RUN_EXTERNAL_AI_TESTS=1`. Nur nach Freigabe ausführen. |

- Marker `@pytest.mark.feature("FP-xxx")` für Paritätsnachweise.
- Netzwerkzugriffe sind in der Suite blockiert (außer bei `smoke`).
- Würfel sind deterministisch über `Rng(seed)`. Kein `random` und kein `time.time()` in Tests ohne Injektion.
- Befehle:
  - `uv run pytest` – alles offline;
  - `uv run pytest -m external_ai` – nur mit Freigabe und Key.

## 8. Logging

- JSON auf stdout mit den Feldern `ts`, `level`, `event`, `request_id`, `campaign_id`, `turn_id`.
- Ein Redaktionsfilter maskiert alle `api_key`-Werte aus `AI_PROVIDERS` (beim Start registriert, auch bei ungültiger Liste), Werte von Umgebungsvariablen `*_KEY`, `*_TOKEN`, `*_SECRET`, `Authorization` sowie bekannte Key-Präfixe.
- KI-Aufrufe loggen nur Metadaten (`purpose`, `provider`, `model`, `tokens`, `cost`, `latency_ms`, `attempts`, `outcome`). Volltext gibt es nur mit `AI_DEBUG_LOG_PROMPTS=true` und nur in eine Datei unter `DATA_DIR/debug/`.

## 9. Sicherheitsanforderungen

- Keine Ausführung externer Prozesse (`subprocess`, `os.system`), kein `eval`/`exec`, kein dynamisches Laden von Code.
- Keine Route liest oder schreibt Provider-Konfiguration. `GET /ai/health` gibt nur Name, Modell und Status zurück.
- Ein Upload hat eine Größenbegrenzung, wird per Magic Bytes geprüft und unter einer generierten ID gespeichert.
- SSE- und Mutationsrouten prüfen `Origin` gegen `ALLOWED_ORIGINS`.
- Ein Kanarien-Test stellt sicher, dass ein gesetzter Test-Key in keiner Antwort und keinem Log vorkommt.

## 10. KI-Adapter

- Schnittstelle `AIGateway` mit `complete_text`, `stream_text` und `complete_structured`. Implementierungen: `LiteLLMGateway` und `FakeGateway`.
- Provider kommen aus `AI_PROVIDERS` und `AI_ROUTES` (Architektur §7.1). Jeder Eintrag trägt seinen Key selbst im Feld `api_key` (`SecretStr`, optional; selbstgehostete Server ohne Key sind erlaubt). Keine Key-Variablen pro Anbieter, keine Sonderregeln für einzelne Provider.
- Alle LiteLLM-Anbieter sind zulässig, auch selbstgehostete. Das Backend startet oder verwaltet aber nie Modellserver.
- Fehler laufen über die `AIError`-Hierarchie. LiteLLM-Exceptions verlassen `app/ai` nie.
- Ob ein Provider streamt, steht in seinem Eintrag (`stream`, Pflichtfeld ohne Standardwert); bei `true` misst die Zeitgrenze Stille.
- Transport-Retries erledigt der LiteLLM-Router, begrenzt und mit Backoff. Ein Format-Retry wird höchstens einmal mit Fehlerfeedback wiederholt; eine leere Antwort wird zusätzlich einmal unverändert neu gestellt (`EMPTY_RETRIES`). Generierungspläne ignorieren harmlose Zusatzfelder (`extra=ignore`), fehlende und falsche Felder werden repariert.
- `response_format` mit JSON-Schema nur, wenn `litellm.supports_response_schema` zutrifft. Native Tool-Calls werden nicht vorausgesetzt.
- Das Budget pro Zug kommt aus `AI_MAX_CALLS_PER_TURN`. Hintergrundjobs laufen nur, wenn `AI_BACKGROUND_ENABLED` gesetzt ist.

## 11. Keine unvalidierten Zustandsänderungen durch KI

- KI-Ausgaben werden zu `ProposedChange`-Objekten. **Nur** `app/ai/proposals.py` übersetzt sie, nach der Validierung, in Domänen-Commands.
- Die Domäne wendet Commands auf eine Kopie des Zustands an. Erst wenn alle erfolgreich sind, wird die Kopie übernommen und persistiert.
- Verworfene Vorschläge werden mit Grund im Zugprotokoll festgehalten.
- Für jeden `ProposedChange`-Typ gibt es Tests für: gültig, ungültige Referenz, Grenzverletzung und Typfehler.
- Ein Code-Review-Kriterium: Kein Pfad von einer KI-Antwort zu einem `state`-Feld führt an `proposals.py` vorbei.
