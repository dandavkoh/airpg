# Bericht B8 – Härtung und Paritätsabnahme Backend (2026-10-14)

Session: S49. Commits: keine (legt der Nutzer an). Kein echter KI-Aufruf, keine externen Smoke-Tests.

## 1. Erledigt

**Arbeitsliste A und B** (Details und Nachweise: [Backend-Roadmap, „Ergebnis der Arbeitsliste“](../roadmap/backend.md#ergebnis-der-arbeitsliste-s49-2026-10-14)):

| ID | Kurz | Status |
|---|---|---|
| B8-01 | „Während du weg warst“ als Verlaufseintrag `while-away`, Sichtungen wie Legacy, FAST-6 | erledigt |
| B8-02 | Kalender einer laufenden Kampagne ersetzen | erledigt |
| B8-03 | NPC-Level-up mit Fähigkeiten und Punkten per KI (PROG-9) | erledigt |
| B8-04 | NPC-`/respec_skills` mit Neuverteilung, atomar | erledigt |
| B8-05 | Dinge teleportieren | erledigt |
| B8-06 | `/time` löst fällige Ereignisse aus | erledigt |
| B8-07 | Jahreszeiten-Texte im Ortsbild-Prompt | erledigt |
| B8-08 | Fahrzeuge aus der Regionsgenerierung: „large“ (Ort) und „huge“ (Region), Ziele auch in ausstehenden und bekannten Regionen | erledigt |
| B8-09 | NPCs aus `npc_appear` im Hintergrund vervollständigen | erledigt |
| B8-10 | Fortschritt der Generierung per SSE (TI-14) | erledigt (ohne Wiederaufnahme, ein neues Spiel ist atomar) |
| B8-11 | Token-Zählung im Stream | war seit B5 erledigt und getestet |
| B8-12 | Bildjobs überleben einen Neustart, laufende enden als `interrupted` | erledigt |
| B8-13 | Händler verkauft aus dem Beutel (Legacy belegt), aber nichts Ausgerüstetes | erledigt |
| B8-14 | Lange Zeitsprünge Tagesabschnitt für Tagesabschnitt | erledigt |
| B8-15 | Story-Teleport, EX-03, Abschluss-NPC-Zug | bestätigt |
| B8-16 | `ponytail:`-Kommentare | geprüft (§4) |

**Zusätzlich:** `GET …/actors/{id}/points` (FP-033), weil Charakterbogen und Statistikseite freie Punkte anzeigen und die Oberfläche keine Formeln auswerten soll. Der Low-Fund des Reviews ist behoben: Anfragekörper über 16 MiB → 413 `payload_too_large`.

**Nachtrag gleicher Tag (Auftrag des Nutzers: „Fahrzeuge finalisieren, offene Punkte der Phase abschließen, Docker reparieren“):** B8-08 vollständig statt Teilumsetzung, B8-10, B8-12, B8-14 und der Low-Fund umgesetzt statt zurückgestellt; Docker-Build geprüft (§2).

## 2. Validierung

- Eingangsprüfung (macOS): ruff, format, mypy grün; `pytest` 987 bestanden, 7 übersprungen.
- Abschluss macOS: `ruff check` und `ruff format --check` grün (188 Dateien), `mypy app` grün (123 Dateien), `pytest` **1015 bestanden, 7 übersprungen** (externe Smoke-Tests ohne `RUN_EXTERNAL_AI_TESTS`).
- **Linux-Container:** `docker build` von `backend/Dockerfile` (Tag `ai-rpg-backend:b8`), darin die Suite mit schreibgeschützt eingebundenem Repository und frisch aus `uv.lock` installierten Abhängigkeiten (Python 3.12.15, Linux x86_64): **1015 bestanden, 7 übersprungen**. Das Image startet als Server, `GET /api/v1/health` → 200.
- **Docker-Problem:** Zwei Builds hingen bei „load metadata for docker.io/library/python:3.12-slim“. Geprüft: Credential-Helper `desktop` antwortet in 0,3 s, der Registry-Proxy von Docker Desktop (`http.docker.internal:3128`) ist erreichbar, `docker pull` und `docker build --pull` laufen (Metadaten in 1,0 s). Nicht mehr reproduzierbar, vermutlich ein vorübergehendes Hängen des Docker-Desktop-Proxys; keine Änderung im Repository nötig. Abhilfe steht in der README.
- Ein Containerlauf zwischendurch meldete die Session-Prüfung „Schreiben außerhalb von `tmp_path`“: Auf dem Host wurde parallel Doku bearbeitet. Die Läufe ohne parallele Änderungen sind grün.

## 2a. Provider-Smoke (Freigabe des Nutzers, 2026-10-14)

Gegen `nvidia_nim/z-ai/glm-5.3-flash`, Details in [docs/ai-provider-notes.md](../ai-provider-notes.md#b8-smoke-2026-10-14-nvidia_nimz-aiglm-53-flash). Neu: `tests/smoke/test_external_b8.py` (5 Tests für die Prompts aus B6–B8).

- Grün: Gateway-Grundlagen, Token-Zählung im Stream, Kalender mit Jahreszeiten-Texten und Fortschritt, NPC-Level-up, NPC-Details, Regionsgenerierung mit Fahrzeug-Schema, Zug auf Deutsch.
- **Gefunden und behoben:** Eine Regionsausfahrt zu einer bekannten Region wurde als doppelter Name abgelehnt; jetzt verbindet sie dorthin wie Legacy `connectExistingRegion` (`test_a_region_exit_to_a_known_region_connects_instead_of_repeating_it`).
- **Rot (Provider), dann umgebaut:** Der B5-Lauf scheiterte am Startplan des neuen Spiels (leere Antworten, flach geschachtelt) und am Start-Ort (erfundene Routine-Orte). Auf Auftrag des Nutzers (2026-10-15): Start in kleinen Antworten, leere Antwort ohne Reparaturverbrauch, Zusatzfelder ignoriert, Routine-Orte verworfen (Roadmap B8, „Nach dem Provider-Smoke“). Wiederholung: **neues Spiel grün**; der Zug danach scheiterte an der Zeitgrenze von 120 s für die nicht gestreamte Extraktion (siehe offene Punkte).
- Beim ersten Versuch las `uv run --env-file` die `.env` nicht und gab dabei die Zeile `AI_PROVIDERS` samt Key in die Ausgabe des Werkzeugs aus (nur im Sitzungsverlauf, in keiner Datei, nicht im Repository). Der Key sollte rotiert werden. Seitdem lädt der Smoke `.env` mit `python-dotenv` im Prozess.

## 3. Phasenspezifische Prüfungen

| Prüfung | Ergebnis |
|---|---|
| `git log --all -- .env` leer | leer; je getrackt war nur `.env.example` |
| Kein Key-Muster in getrackten Dateien und History | `git grep` (Arbeitskopie) und `git log --all -G` (History) für `sk-or-v1-…`, `sk-…`, `nvapi-…`, `AIza…`, `ghp_…`, private Schlüssel: nur Test-Kanarien; `api_key`-Werte in der History nur Platzhalter und Kanarien |
| Kanarien-Suche in allen Antworten | suiteweit über `tests/conftest.py` (jede App mit Fake-KI trägt den Key, jede Antwort wird geprüft), Selbsttest `test_the_suite_wide_canary_watch_catches_a_leak`; 1007 Tests ohne Fund |
| Pfad-Fuzzing | `test_hostile_path_parameters_on_every_route`: alle Routen mit Pfadparametern aus OpenAPI, 16 Werte, alle Methoden (über 2000 Aufrufe): kein 5xx, kein Dateiinhalt außerhalb `DATA_DIR`, nichts außerhalb geschrieben |
| Upload-Tests | seit S46 (`tests/api/test_images.py`): 413, 415, Polyglots, kaputte Strukturen, SVG |
| Jede FP-Zeile P0–P2 | kein `PLANNED` mehr: `MIGRATED` mit Test, `DEFERRED`/`EXCLUDED` mit Begründung, oder „Backend MIGRATED, UI → Sxx“ mit Testreferenz; alle in der Parität genannten Testnamen existieren (geprüft per Skript) |
| B8-01 bis B8-16 | erledigt oder begründet eingetragen (§1) |
| Zuglatenz mit Fake-KI < 200 ms | `test_a_turn_without_ai_time_stays_under_200_ms`: Median 82–92 ms bei 2000 Verlaufseinträgen (vorher ~470 ms; behoben, §5) |
| Körpergröße (Low-Fund) | behoben: `test_oversized_request_bodies_are_refused_before_parsing` |
| 4-MB-Spielstand schreiben < 100 ms | `test_writing_a_4_mb_save_stays_under_100_ms`: 4,8 MB, Median 53–78 ms (mit `fsync`) |
| Keine offenen High/Critical-Funde | keine; der eine Low-Fund (Größenlimit für Anfragekörper) ist behoben, siehe [Architektur §12](../architecture.md#12-sicherheitskonzept) |

## 4. `ponytail:`-Kommentare (B8-16)

| Ort | Grenze | Reicht für die Parität? |
|---|---|---|
| `core/logging.py:30` | Umgebung pro Logzeile durchsucht | ja, Logvolumen klein |
| `ai/gateway.py:469` | Debug-Datei ohne Größenlimit | ja, nur opt-in |
| `ai/gateway.py:495` | Versuche bei Fehlern geschätzt | ja, nur Metadaten |
| `ai/proposals.py:775` | eine Kopie pro Vorschlag | ja; mit geteilten Verlaufseinträgen im Budget gemessen |
| `ai/proposals.py:1243` | wichtige NPCs nach aktuellem Ort gezählt | ja |
| `persistence/repository.py:93`, `application/campaign_service.py:273` | ein Backend-Prozess | ja, Architektur §8.2 |
| `persistence/repository.py:208` | zwei atomare Schreibvorgänge | ja, kein Datenverlust |
| `persistence/images.py:20` | Signaturprüfung statt Neukodierung | ja, keine neue Abhängigkeit |
| `application/campaign_service.py:919` | Ereignisse bei Ankunft ohne Zugbudget | ja, `max_event_resolutions` begrenzt |
| `application/turn_service.py:91` | wartender Zug hält den Lock 15 min | ja, Abbruch möglich |
| `application/turn_service.py:428` | fertige Zugereignisse im Speicher | ja, Datensatz liegt auf der Platte |
| `main.py` (neu) | Körperlimit prüft die angegebene Länge | ja; Proxy-Limit in Phase I |
| `domain/rules/dice.py:60` | kein Reroll-/Exploding-Syntax | ja, kein Legacy-Inhalt nutzt sie (geprüft per `grep` in `defs`, `prompts`, Config) |
| `domain/characters/needs.py:158` | `relative_to_level` nicht umgesetzt | ja, keine mitgelieferte Leiste nutzt es |

## 5. Abweichungen von der Planung

Begründet in der [Backend-Roadmap, „Abweichungen (B8)“](../roadmap/backend.md); Architektur §9.2, §10, §12 nachgezogen. Kurz:

- B8-01 deterministisch statt KI-Prompt; Sichtungen wie Legacy; `last_visited` = zuletzt dort (auch beim Verlassen gesetzt).
- B8-03 Attribut-Budget = Wachstum des Pools (`RaiseAttributes`), wie Legacy.
- B8-08 „huge“-Fahrzeuge: Der Eingang der Fahrzeugregion trägt die `VehicleInfo` (`whole_region`) statt eines Regionsfelds; ein Mechanismus für beide Größen.
- B8-10 ohne Generierungsjob: zweiter Kanal für den Fortschritt, die Anfrage bleibt synchron (kein Breaking Change).
- Performance: `HistoryEntry` unveränderlich, Kopien teilen die Einträge; JSON-Schema pro Klasse gecacht.
- Test-Infrastruktur: `make_app` mit Fake-KI trägt immer einen Kanarien-Key; `FakeGateway.add` für Antworten, die vom erreichten Zustand abhängen.
- Keine neue Abhängigkeit, keine `schema_version`-Änderung (alle neuen Felder additiv).

## 6. Offen und Überträge

- **Provider-Smoke erledigt** (§2a), Abhilfen für den Startplan umgesetzt. Die Zugaufrufe (Deutung, Extraktion) waren nicht gestreamt und scheiterten mit dem langsamen freien Modell an `AI_TIMEOUT_SECONDS=120`. Entschieden und umgesetzt: Streaming pro Provider (`"stream"` in `AI_PROVIDERS`, Pflichtfeld ohne Standardwert). B5-Lauf damit wiederholt: **grün** (neues Spiel, Zug, Bewegung; Details in `docs/ai-provider-notes.md`). Alle 12 Smoke-Tests waren damit mindestens einmal grün.
- **NVIDIA-Key rotieren** (§2a).
- **Phase I:** Frontend-Bundle ohne Secrets (TI-05), Port-Bind in Compose (TI-06), Körperlimit zusätzlich im Reverse-Proxy.
- **Frontend:** alle Zeilen „Backend MIGRATED, UI → Sxx“ in der Parität; S42 zeigt `while-away` an (JSON `WhileAway`); der Client nutzt `progress_id` für neues Spiel und Bewegung.
- Unverändert: Modellwahl wegen Tempo (Nutzer: kleines freies Modell für Entwicklung und Tests, später ein schnelleres zum Spielen).

## 7. Commit-Vorschlag

`feat(backend): B8 hardening and parity – while-you-were-away, calendar replacement, NPC progression, thing teleport, seasonal image texts, generated large and huge vehicles, NPC details, generation progress, persistent image jobs; suite-wide canary watch, path fuzzing, body limit, performance budget`

## 8. Nächste Phase

Frontend ab F0 (S15); danach S42 (F6) mit „während du weg warst“.
