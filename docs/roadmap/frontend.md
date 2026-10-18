# Frontend-Roadmap

> Status: **Planung, Stand 2026-10-11. Keine Phase begonnen.** Die Umsetzung beginnt erst nach ausdrücklicher Freigabe (siehe `/AGENTS.md` §2).
> Grundlagen: [Architektur §6, §9](../architecture.md), [Feature-Parität §9](../feature-parity.md), [Backend-Roadmap](backend.md).

## Reihenfolge und Abhängigkeiten zum Backend

```mermaid
flowchart LR
  F0[F0 Gerüst] --> F1[F1 Designsystem]
  F1 --> F2[F2 App-Shell, Kampagnen,<br/>Zustände, Diagnose]
  F2 --> F3[F3 Neues Spiel & Weltprofil]
  F3 --> F4[F4 Abenteuer-Ansicht<br/>Zug + SSE]
  F4 --> F5[F5 Charakter, Inventar, Quests]
  F5 --> F6[F6 Systeme P1]
  F6 --> F7[F7 Systeme P2 & Spielleitung]
  F7 --> F8[F8 Qualität & Paritätsabnahme]
  B0((B0)) -.-> F0
  B5((B5 API P0)) -.-> F3
  B6((B6)) -.-> F6
  B7((B7)) -.-> F7
```

Abhängigkeiten zum Backend:

- **F0–F2 parallel zu B1–B4:** Diese Phasen brauchen nur `/health`, `/ai/health` und die Kampagnenliste aus B2/B5. Wo der Endpunkt noch fehlt, wird gegen das OpenAPI-Dokument mit MSW **nur in Tests** gearbeitet.
- **Ab F3 echte Endpunkte:** Jede Phase beginnt erst, wenn die zugehörigen Backend-Endpunkte im OpenAPI-Dokument stehen und getestet sind.
- **Keine Mock-Daten im Produktcode:** Mock-Daten gibt es ausschließlich in Tests und Storybook-ähnlichen Demos. Storybook ist nicht geplant.

## Gemeinsame Definition of Done (jede Phase)

1. `npm run typecheck`, `npm run lint` und `npm test` (Vitest) sind grün. Playwright-Specs der Phase laufen grün gegen das echte Backend mit Fake-KI.
2. Jede Oberfläche hat einen definierten Lade-, Fehler-, Leer- und Erfolgszustand, und jeder davon ist getestet.
3. Barrierefreiheit:
   - Tastaturbedienung aller Interaktionen;
   - sichtbarer Fokus;
   - axe-Prüfung (`@axe-core/playwright`) ohne `serious`/`critical`-Funde;
   - Kontrast ≥ 4.5:1 für Text.
4. Responsiv geprüft bei 375 px, 768 px und 1280 px (Playwright-Screenshots pro Phase).
5. Tests tragen die FP-ID im Titel. Erst dann wird das UI-Feature in `feature-parity.md` auf `MIGRATED` gesetzt.
6. Keine Secrets oder Provider-Variablen im Frontend. `VITE_*` enthält nur öffentliche Werte, ein Prüfskript läuft in der CI.
7. Am Ende jeder Phase ein Kurzbericht mit erledigten Punkten, Testergebnissen und offenen Punkten.

---

## F0 – Projektgerüst

| Feld | Inhalt |
|---|---|
| **Ziel** | Lauffähiges Vite-, React- und TS-Projekt mit Test- und Lint-Infrastruktur und generiertem API-Client. |
| **Umfang** | `frontend/` mit `package.json` (inkl. Lockfile), `vite.config.ts` (Proxy `/api` auf das Backend), TS strict, ESLint, Tailwind, Vitest mit Testing Library, MSW (nur Tests), Playwright, Skript `generate:api` (`openapi-typescript` gegen `/api/v1/openapi.json`), i18n-Gerüst (i18next, `en` als Quelle, `de`-Katalog angelegt; Lint gegen fest eingebaute JSX-Texte). |
| **Komponenten** | `app/`, `api/client.ts`, `api/schema.d.ts` |
| **Voraussetzungen** | Freigabe. B0 (OpenAPI erreichbar). Node-Version wird festgelegt (`.nvmrc`). |

**Schritte**

1. Projekt anlegen.
2. `client.ts`: `fetch`-Wrapper mit dem Fehlerformat (Problem Details → typisierter `ApiError`), `request_id` im Fehlerobjekt, Abbruch per `AbortSignal`.
3. `sse.ts`: `EventSource`-Wrapper mit Reconnect. Endet ein Stream, holt er den Endstand per GET.
4. i18n-Setup: Sprache aus `localStorage`, sonst aus `navigator.language` (Unterstützt: en, de; sonst en). Test für die Gleichheit der Schlüssel zwischen `en` und `de`.
5. CI-Skripte.

**Tests**

- `client.ts` mit allen Fehlerformen (422 mit Feldfehlern, 409 `pending_choice`, 503 `ai_unavailable`, Netzwerkfehler).
- `sse.ts` bei Abbruch und Reconnect.

**Akzeptanzkriterien**

- `npm run dev` zeigt die leere Shell.
- `npm run build` ist erfolgreich.
- Die generierten Typen kompilieren.

**Risiken**

- Drift zwischen OpenAPI und Typen. Gegenmaßnahme: Das Generieren gehört zum CI-Check (`git diff --exit-code`).

**Ergebnis (S15, 2026-10-18), Phase F0 abgeschlossen:** alle Akzeptanzkriterien erfüllt, Nachweise in `docs/progress.md`. Abweichungen:
- `generate:api` liest das committete `backend/openapi.json` (Drift-Test im Backend: `tests/api/test_openapi.py`) statt eines laufenden Servers; damit braucht die Generierung kein Backend. `npm run check:api` = generieren + `git diff --exit-code`.
- Reconnect in `sse.ts`: Nach jedem Streamende entscheidet `GET …/turns/{tid}`. Läuft der Zug noch, wird der Stream neu geöffnet (das Backend spielt frühere Ereignisse erneut ab), höchstens `MAX_RECONNECTS` = 3 Mal mit wachsender Pause; danach wird der laufende Zug zurückgegeben. Der eingebaute Reconnect von `EventSource` wird nicht genutzt.
- Ereignis-Payloads (`status`, `roll` …) stehen nicht im OpenAPI-Dokument. `sse.ts` reicht sie als `unknown` weiter, statt Typen von Hand zu duplizieren; die Auswertung kommt mit F4.
- Lint gegen fest eingebaute UI-Texte über ESLints `no-restricted-syntax` (JSX-Text mit Buchstaben; `aria-label`, `aria-description`, `title`, `alt`, `placeholder` als Literal), ohne Zusatz-Plugin. Ein Test (`scripts/eslint-ui-text.test.ts`) belegt, dass die Regel greift.
- Playwright läuft in F0 nur gegen den Dev-Server (leere Shell). E2E gegen das echte Backend mit Fake-KI kommt wie geplant in F2. `@axe-core/playwright` kommt mit F1 (`/_design`).

---

## F1 – Designsystem

| Feld | Inhalt |
|---|---|
| **Ziel** | Ein atmosphärisches, konsistentes und zugängliches Fundament, bevor die ersten Feature-Screens entstehen, mit austauschbaren Themes je Setting (Entscheidung F-05, [Architektur §6.1](../architecture.md#61-themes-entscheidung-f-05-des-nutzers-2026-10-18)). |
| **Umfang** | Theme-System (semantische Tokens, `data-theme`, Registry), die Themes `fantasy`, `cyberpunk` und `journal`, Tailwind-Preset, selbst gehostete Schriften je Theme, Primitives, Zustandskomponenten und die Effekt-Grundlage. Dokumentation in `frontend/AGENTS.md` §Designsystem. |
| **Komponenten** | `design/` (Pflicht-Tokens, Preset, `primitives/*`, `effects/*`), `themes/<id>/*`, `themes/index.ts` |
| **Voraussetzungen** | F0. |

**Schritte**

1. Theme-System:
   - Liste der Pflicht-Tokens als semantische Rollen: Flächen (Basis, erhöht, Lesebereich), Text, Akzente (Aktion, Hervorhebung, KI-Status), Semantik (Erfolg, Gefahr, Warnung, Info), Ergebnisgrade (kritischer Erfolg bis kritischer Fehlschlag), Schriftrollen, Abstände, Radien, Schatten, Hintergrund-Textur, Bewegungsdauern mit `prefers-reduced-motion`;
   - `data-theme` am `<html>`-Element, `ThemeProvider` mit der Rangfolge Kampagnen-Überschreibung vor Weltprofil (optional) vor App-Standard, stiller Rückfall bei fehlender oder unbekannter ID;
   - Registry `themes/index.ts`; Schriften und Texturen werden nur für das aktive Theme geladen.
2. Drei Themes mit allen Pflicht-Tokens:
   - `fantasy`: Nacht, Tinte, Pergament, Glut und Gold, Arkan-Violett;
   - `cyberpunk`: Bildschirmflächen, Neon-Akzente, Terminal-/Monospace-Schrift, Scanlines nur im Hintergrund;
   - `journal` („Tagebuch“): Gegenwart, Notizbuch- bzw. Smartphone-Anmutung.
   - Typografie je Theme in drei Rollen (Erzählung, Display, UI mit tabellarischen Ziffern), z. B. „Literata“ für die Fantasy-Erzählung; die Auswahl wird begründet und in `frontend/AGENTS.md` eingetragen, die Schriften kommen über `@fontsource`.
2a. Effekt-Grundlage `design/effects/`: Varianten für das Erscheinen von Text (`ink`, `typewriter`, `message`) und für Hervorhebungen (`glow-arcane`, `glow-neon`, `marker`), jeweils mit `prefers-reduced-motion`. Die Würfel-Varianten entstehen mit der Wurfkarte in F4.
3. Primitives:
   - Button-Varianten, Panel/Card;
   - Dialog (Radix), Tabs (Radix), Tooltip/Popover (Radix);
   - Badge, Meter (für HP und Bedürfnisse, mit Text-Alternative), Toast.
4. Zustandskomponenten: Skeleton, EmptyState, ErrorState (mit `request_id` und Retry), InlineFieldError.
5. Eine Demo-Seite `/_design`, die nur im Dev-Build erreichbar ist, mit allen Primitives in allen Zuständen und einem Theme-Umschalter (alle registrierten Themes).
6. Kurzanleitung „Neues Theme anlegen / entfernen“ in `frontend/AGENTS.md`.

**Tests**

- Komponenten-Tests für Tastaturbedienung (Dialog: Fokusfalle, Escape, Fokus-Rückgabe; Tabs: Pfeiltasten).
- Generischer Theme-Test für **jedes** registrierte Theme: alle Pflicht-Tokens definiert, Kontrast der Text-Token-Paare (Skript), axe auf `/_design` im jeweiligen Theme.
- Umschalten: `data-theme` wechselt ohne Neuladen; unbekannte ID → App-Standard.
- Kein Farbwert und kein Theme-Name in Komponenten (Lint-Regel oder Test über die Tailwind-Klassen).

**Akzeptanzkriterien**

- Alle Primitives sind dokumentiert und in allen drei Themes getestet.
- Kein Token-Paar für Text liegt in irgendeinem Theme unter 4.5:1.
- Ein viertes Test-Theme lässt sich mit einem Ordner und einer Registry-Zeile anlegen und wieder entfernen, ohne andere Dateien zu ändern (im Bericht nachgewiesen).

**Risiken**

- „Atmosphärisch“ gegen „lesbar“. Gegenmaßnahme: Lesbarkeit hat Vorrang; Texturen nur in Hintergründen, nie hinter Fließtext.
- Drei Themes vervielfachen den Prüfaufwand. Gegenmaßnahme: ein generischer Theme-Test statt Einzelprüfungen; Features kennen keine Themes.

**Ergebnis (S16, 2026-10-18), Phase F1 abgeschlossen:** alle Akzeptanzkriterien erfüllt, Nachweise in `docs/progress.md`. Abweichungen und Präzisierungen:
- Registry als eine Re-Export-Zeile pro Theme; Theme-Namen stehen im Manifest und werden als i18n-Schlüssel `themes:<id>` registriert (Architektur §6.1 „Umsetzung“), damit Anlegen/Entfernen keine Sprachkataloge berührt.
- Der generische Theme-Test läuft im Browser (`e2e/design.spec.ts`): Pflicht-Tokens über `getComputedStyle`, Kontrast aus den vom Browser aufgelösten Farben, axe im Ruhezustand (reduzierte Bewegung, Effekte beendet), dazu Überlauf und Screenshots bei 375/768/1280 px. Das Skript für die Kontrastprüfung ist damit Teil von `npm run test:e2e`, nicht eigenständig.
- „Kein Farbwert und kein Theme-Name in Komponenten“ als ESLint-Regel (`no-restricted-syntax`, Theme-Namen aus den Ordnern unter `src/themes/`), belegt durch `scripts/eslint-theme-literals.test.ts`. In Testdateien gilt die i18n-Regel nicht mehr (Fixtures sind keine Produkt-UI), die Farb- und Theme-Namen-Regel schon.
- Zusätzliches Primitive `OutcomeBadge` (Ergebnisgrad mit Farbe, Glyphe und Text), weil „Ergebnisgrade nie nur über Farbe“ eine gemeinsame Umsetzung braucht. DropdownMenu entsteht erst mit dem ersten Feature, das es braucht. Toast ist eigener Code.
- Abstände kommen weiter aus der Tailwind-Skala (themenunabhängig); Spacing-Tokens je Theme waren nicht nötig.

---

## F2 – App-Shell, Kampagnenverwaltung, Diagnose

| Feld | Inhalt |
|---|---|
| **Ziel** | Navigation, Kampagnenliste (laden, anlegen, löschen in den Papierkorb, Snapshots wiederherstellen), globale Fehlerbehandlung, KI-Status. |
| **Umfang** | FP-100 (UI), FP-101 (Snapshots-UI), NF-06, FP-152 (als Diagnose-Ansicht: Version, Datenverzeichnis, KI-Status, ohne Secrets). |
| **Komponenten** | `app/AppShell`, `features/campaigns/*`, `features/diagnostics/*` |
| **Voraussetzungen** | F1; Backend B2/B5 (Kampagnen-Endpunkte). |

**Schritte**

1. Routing.
2. ErrorBoundary.
3. Toasts für Mutationen.
4. Kampagnenliste mit Leerzustand („Noch kein Abenteuer“) und Bestätigungsdialog beim Löschen.
5. Snapshot-Liste mit Wiederherstellen.
6. Banner „KI nicht konfiguriert“ bei `ai != configured`.
7. UI-Sprachumschalter (en/de) in den Einstellungen. Datumsangaben wie „zuletzt gespielt“ über `Intl`.
8. App-Standard-Theme in den Einstellungen (F-05); Kampagnenliste und Einstellungen erscheinen in diesem Theme, eine geöffnete Kampagne in ihrem eigenen.

**Tests**

- Liste in allen Zuständen.
- Löschen mit Bestätigung.
- Wiederherstellen.
- Banner.
- E2E: Kampagne anlegen und erscheint nach Reload.

**Akzeptanzkriterien:** Jeder Pfad ist auch ohne Maus bedienbar; die Fehlerzustände zeigen die `request_id`.

**Ergebnis (S17, 2026-10-18), Phase F2 abgeschlossen:** alle Akzeptanzkriterien erfüllt, Nachweise in `docs/progress.md`. Abweichungen und Präzisierungen:
- **Kampagne anlegen** heißt im Backend „neues Spiel“ (`POST /campaigns`, Architektur §9.2) und braucht Weltprofil und Charakter, also die Bildschirme aus F3. Die E2E-Specs legen Kampagnen deshalb über die API an (Fake-KI); der Leerzustand nennt nur den nächsten Schritt, ohne Platzhalter-Knopf. Der Knopf „Neues Spiel“ kommt mit S18.
- **E2E-Backend:** `backend/tests/e2e_server.py` startet die echte App mit `FakeGateway.from_file(AI_FAKE_SCRIPT)`, nur bei `APP_ENV=test`, ohne `.env` und mit leerem `AI_PROVIDERS`; `--write-script` erzeugt das Skript aus `tests/scripts.py` (Antworten für zehn neue Spiele). Die Datei liegt unter `tests/`, das Docker-Image kopiert nur `app/`: Der Fake ist in Produktion nicht aktivierbar (Architektur §14), ohne einen Schalter in `app/`. Playwright startet Backend (Port 8765) und Vite (Port 5174) selbst, mit frischem Datenordner pro Lauf und einem Worker, weil die Fake-KI in Skriptreihenfolge antwortet. Gegen `docker compose` laufen die E2E-Tests erst ab I1.
- **Fehlerbehandlung:** Die ErrorBoundary ist das `errorElement` von React Router, einmal an der Wurzel und einmal an einer pfadlosen Kind-Route, damit Kopfzeile, Navigation und KI-Banner bei einem Bildschirmfehler stehen bleiben. Fehler von Mutationen bleiben im Dialog sichtbar (`ErrorState` mit `request_id`) statt als Toast, weil ein Toast nach fünf Sekunden verschwindet und die `request_id` mitnähme. Abfragen wiederholen nur Netzwerk- und Serverfehler (höchstens zweimal), keine 4xx.
- **Toasts** nur beim Löschen (wohin die Kampagne ging) und Wiederherstellen (keine sichtbare Änderung in der Liste); ein neuer Spielstand erscheint sichtbar in der Liste.
- **Spielstand von Hand sichern** (`POST …/snapshots`) ist dazugekommen: Eine neue Kampagne hat vor dem ersten Zug keinen Spielstand, Wiederherstellen wäre sonst erst nach dem ersten Zug prüfbar. Umbenennen (`PATCH`) hat noch keine Oberfläche.
- **„Geöffnete Kampagne in ihrem eigenen Theme“** entfällt in F2: Es gibt noch keine Kampagnenansicht und kein `WorldProfile.theme` (S18/S19). Die Einstellungen setzen den App-Standard.
- **Primitives:** `Dialog` hat `actions` und `closeLabel` (Bestätigungsdialoge), `buttonClass()` gibt Links das Aussehen eines Buttons, `Panel` beschriftet seine Region jetzt über die Überschrift (`aria-labelledby`, war dokumentiert, aber nicht umgesetzt). `ThemeSwitcher` liegt jetzt in `src/design/theme/` (Einstellungen und `/_design`).
- **Überschriften:** Jede Seite hat eine eigene `h1`; der App-Name in der Kopfzeile ist ein Link zur Kampagnenliste.

---

## F3 – Neues Spiel und Weltprofil (Basis)

| Feld | Inhalt |
|---|---|
| **Ziel** | Ein Spiel starten können. |
| **Umfang** | FP-149 (FP-047), FP-076 (Grundfelder), FP-048 (Profile laden und speichern), NF-12 (Kampagnensprache), NF-13 (Startprofile). |
| **Komponenten** | `features/new-game/*`, `features/world-profiles/*` (Basis) |
| **Voraussetzungen** | B5 (Neues-Spiel-Endpunkte). |

**Schritte**

1. Mehrstufiges Formular: Welt → Charakter → Attribute und Skills verteilen → Zusammenfassung.
2. Punkteanzeige. Die Validierung und die Grenzen kommen vom Backend, der Client zeigt sie nur an.
2a. Kampagnensprache wählen (Liste gängiger BCP-47-Codes plus freie Eingabe), Standard ist die UI-Sprache. Mitgelieferte Startprofile (NF-13) zur Auswahl.
2b. Theme (F-05): Das Weltprofil bekommt das additive, optionale Feld `theme` (Theme-ID; leer = App-Standard-Theme; Backend prüft nur das ID-Format, kein `schema_version`-Sprung; Startprofile: `frontier-fantasy` → `fantasy`, `salvage-station` → `cyberpunk`; Test). Im Formular wählbar aus den registrierten Themes, mit Live-Vorschau des gewählten Themes.
3. Generierungsfortschritt per SSE, Abbrechen möglich, verständliche Fehlertexte.

**Tests**

- Formularvalidierung mit Backend-Fehlern (422 → Feldfehler).
- Fortschrittsanzeige.
- Abbruch.
- E2E: komplettes neues Spiel mit Fake-KI.

**Akzeptanzkriterien:** Die Legacy-E2E `new-game.smoke` ist sinngemäß nachgebaut und grün.

**Risiken**

- Lange Generierungsdauer. Gegenmaßnahme: Fortschrittsphasen benennen und Hinweis auf Dauer geben.

**Ergebnis (S18, 2026-10-18), Phase F3 abgeschlossen:** alle Akzeptanzkriterien erfüllt, Nachweise in `docs/progress.md`. Abweichungen und Präzisierungen:

- **Feldname `ui_theme` statt `theme`:** `WorldProfile.theme` war schon das erzählerische Thema (Freitext für die Prompts, S12). Umbenennen hätte gespeicherte Profile und Kampagnen berührt; das neue Feld ist additiv und optional (Architektur §6.1).
- **Kleine Backend-Ergänzungen über das Theme-Feld hinaus**, weil die Schritte 2 und 3 sonst nicht umsetzbar waren: `POST /world-profiles/{id}/character-check` (die Punkteanzeige braucht Pools und Grenzen, bevor es eine Kampagne gibt; der Client rechnet nichts), Regelfehler mit Feldpfad und `type` im 422, Abbruch der Generierung beim Schließen der Anfrage (vorher lief sie unsichtbar weiter und legte die Kampagne trotzdem an), `ProgressEvent` in der OpenAPI. Dabei behoben: Punkte wurden in Reihenfolge der Anfrage verteilt, sodass eine Erhöhung vor der sie bezahlenden Senkung abgelehnt wurde (Regressionstest unter BUG-07).
- **Startdatum** gehört zum Weltprofil (`StartProfile.start_time`, Architektur): wählbar im Dialog „Als Weltprofil speichern“ (Monat, Tag nach Monatslänge, Stunde), im Formular angezeigt. „Laden“ eines Profils heißt, es in Schritt 1 zu wählen. Löschen eigener Profile und weitere Felder bleiben dem Weltprofil-Editor (S24).
- **Nach dem Start** zeigt das Formular das Intro und führt zur Kampagnenliste; die Abenteuer-Ansicht folgt in F4 (Legacy springt in den Abenteuer-Tab).
- **Abbruch im E2E:** Die Fake-KI antwortet sofort und in Skriptreihenfolge; ein abgebrochenes Spiel im E2E würde das Skript verschieben. Abbruch ist deshalb im Komponententest (MSW) und im Backend-Test (echter ASGI-Disconnect) nachgewiesen.

---

## F4 – Abenteuer-Ansicht (Zug)

| Feld | Inhalt |
|---|---|
| **Ziel** | Das Herzstück: lesen, handeln, Ergebnis verstehen. |
| **Umfang** | FP-140, FP-001, FP-002, FP-003 (Wurfanzeige), FP-016, FP-026, FP-027, FP-064 (Ausgänge als Aktionen), FP-020 (Sperren-Dialog). |
| **Komponenten** | `features/adventure/{StoryLog,ActionInput,TurnProgress,RollCard,ChangeSummary,ScenePanel,ExitList}` |
| **Voraussetzungen** | B5 (Züge, SSE, Szene, Bewegung). |

**Schritte**

1. **Verlauf:** virtualisiert ab einer gemessenen Grenze. Typografie für Erzähltext; Spieleraktionen optisch abgesetzt. Erzählcontainer mit `lang` der Kampagnensprache. Die Spielzeit wird aus `{day_index, minute}` und den Kalenderdaten formatiert.
2. **Eingabe:** mehrzeilig, Enter zum Senden, Shift+Enter für Zeilenumbruch, Präfixhilfe.
3. **Laufender Zug:** Phasenanzeige und Erzähltext als Stream (`aria-live="polite"`, höchstens ein Update pro Absatz).
4. **Wurfkarte:** Würfel, Summe, DC, Ergebnisgrad, farbcodiert und mit Text. Kurze Animation, die bei `prefers-reduced-motion` entfällt. Die Animation ist die Würfel-Variante des aktiven Themes (`dice-ink`, `dice-digital`, `dice-phone`, Architektur §6.1).
4a. **Theme-Effekte der Erzählung:** Neue Absätze erscheinen mit der Text-Variante des Themes (Tinte, Terminal, Nachricht); der Stream bleibt lesbar, und die Effekte verzögern weder die Anzeige noch die Eingabe.
5. **Änderungszusammenfassung:** gruppiert (Items, Gesundheit, Bedürfnisse, Quests …). Verworfene Vorschläge nur im Debug-Modus.
6. **Szenen-Panel:** Ort, NPCs, Dinge, Ausgänge.
7. **Fehler:** `ai_unavailable` oder `ai_rate_limited` mit Retry. Ein Abbruch erhält den eingegebenen Text.

**Tests**

- Komponenten-Tests der Zustände.
- SSE-Sequenz mit Abbruch und Reconnect.
- E2E: 3 Züge, Bewegung, Neuladen der Seite während eines Zuges zeigt den korrekten Endstand.

**Akzeptanzkriterien**

- Kein Zustand wird clientseitig berechnet. Ein Test prüft, dass die Wurfwerte unverändert aus der Antwort stammen.
- Mobile 375 px: Eingabe und letzter Absatz sind ohne Scrollen sichtbar.
- Die Abenteuer-Ansicht ist in allen registrierten Themes gleich bedienbar (E2E einmal je Theme).

**Risiken**

- Performance bei langen Verläufen. Gegenmaßnahme: messen und erst dann virtualisieren.

**Ergebnis (S19, 2026-10-18), Phase F4 abgeschlossen:** alle Akzeptanzkriterien erfüllt, Nachweise in `docs/progress.md`. Abweichungen und Präzisierungen:

- **Kleine Backend-Ergänzung:** `SceneView.language` (Kampagnensprache für `lang`) und `SceneView.ui_theme` (Theme des Weltprofils). Beides lag nur im Spielstand; ohne Feld in einer Kampagnen-Antwort war weder `lang` noch das Kampagnen-Theme möglich (Übertrag aus S18). Additiv, kein `schema_version`-Sprung.
- **Komponenten** wie geplant (`StoryLog`, `ActionInput`, `TurnProgress`, `RollCard`, `ChangeSummary`, `ScenePanel`, `ExitList`), dazu `StoryEntry`, `LockDialog` (FP-020), `CampaignThemeSelect` (NF-15) und der Hook `useTurn`. Ein Zug wird über `client_turn_id` in `sessionStorage` (UI-Zustand, nur dieser Tab) gemerkt; nach einem Neuladen folgt die Seite ihm erneut (das Backend spielt die Ereignisse nach) und endet auf dem GET-Stand.
- **Verlauf nicht virtualisiert:** Es werden die letzten 200 Einträge geladen (`HISTORY_LIMIT`) und vollständig gerendert. Eine Messung mit langen Verläufen steht aus; erst dann wird virtualisiert (Risiko oben).
- **Wurfkarte und Änderungen** gibt es für Züge, die in diesem Tab gespielt wurden: Der Verlauf (`GET …/history`) enthält keine Würfe. Ältere Züge zeigen nur ihren Text. Verworfene Vorschläge werden nicht gezeigt; einen Debug-Modus gibt es noch nicht (Übertrag).
- **Sperren-Dialog (FP-020):** Quest-Angebote werden direkt im Dialog angenommen oder abgelehnt, damit das Spiel nicht hängen bleibt. Die Fähigkeitswahl erklärt der Dialog nur; ihre Basis kommt in S20 (F5, vorgezogen), der vollständige Ausbau in S37 (F6, Liste dort).
- **Nach dem Start eines neuen Spiels** geht es direkt in die Abenteuer-Ansicht; das Intro ist dort der erste Eintrag (Übertrag aus S18, `GameStarted` entfällt).
- **Mobile Navigation (FP-156):** Unter 768 px schalten zwei Knöpfe (`aria-pressed`) zwischen Geschichte und Szene. Die Lightbox aus FP-156 gehört zu den Bildern (F7) und ist offen.
- **E2E-Fake-KI:** `tests/e2e_server.py` antwortet jetzt mit `CyclingFake` reihenfolgeunabhängig im Kreis, je Zweck oder `Zweck:Schema` (`{n}` macht generierte Namen eindeutig). So können E2E-Tests in beliebiger Zahl und Reihenfolge Spiele starten, Züge spielen und sich bewegen.
- **Abbruch im E2E** ist wie in F3 nicht möglich (die Fake-KI antwortet sofort); Abbruch, Reconnect und Neuladen sind in Komponenten- und SSE-Tests nachgewiesen, Neuladen zusätzlich im E2E.

---

## F5 – Charakterbogen, Inventar, Ausrüstung, Quests

| Feld | Inhalt |
|---|---|
| **Ziel** | Den eigenen Zustand verstehen und verwalten. |
| **Umfang** | FP-141, FP-143, FP-042, FP-043, FP-033 (Skill steigern), FP-090 (Angebot annehmen oder ablehnen, Liste, Ziele), **FP-034 Fähigkeitswahl (Basis)**. |
| **Komponenten** | `features/character/*`, `features/quests/*` |
| **Voraussetzungen** | B5. |

**Schritte**

1. Charakterbogen: Attribute mit Aufschlüsselung der Modifikatoren (Tooltip), Skills, Gesundheit, Bedürfnisse, Status.
2. Inventar mit Ausrüstungsslots. Ausrüsten per Klick und per Tastatur; Drag-and-drop nur als Zusatz.
3. Questangebot als Dialog (blockiert Züge gemäß FP-020).
4. **Fähigkeitswahl (Basis, FP-034)**, vorgezogen aus S37 (Entscheidung des Nutzers, 2026-10-18): Ohne sie bleibt das Spiel nach dem ersten Level-up in der UI hängen (409 `pending_choice` ohne Ausweg), und S21 („spielbar im Browser“) wäre nicht erreichbar. Die Basis muss **fachlich vollständig korrekt** sein; „Basis“ heißt nur: ohne den Komfort der Liste in F6.
   - Erreichbar aus dem Sperren-Dialog (Fall `ability_selection`, heute nur Erklärung) und aus dem Charakterbogen; ohne offene Wahl nicht sichtbar.
   - `GET …/player/ability-selection`; sind die Optionen noch nicht erzeugt (`options_ready = false`), erzeugt ein Knopf sie mit `POST …/ability-selection/options` (ein KI-Aufruf): Ladezustand, Fehler je `code` (`ai_unavailable`, `ai_rate_limited`, `budget_exceeded` …) mit Retry.
   - Optionen mit Name, Typ, Level und Beschreibung in der Kampagnensprache (`lang`); `preselected` ist vorausgewählt.
   - Genau `required` Optionen wählen; die Zahl gibt das Backend vor, der Client rechnet nichts nach und schickt `{level, selected}`. 422 erscheint verständlich im Dialog, die Auswahl bleibt erhalten.
   - Nach Erfolg gezielte Invalidierung (Spieler, Wahl, Szene); ist eine weitere Stufe offen, folgt deren Wahl direkt; danach sind Züge und Bewegung wieder möglich.
   - Tastatur allein, axe, 375/768/1280 px, Texte in `en`/`de`.

**Tests**

- Darstellung der Modifikatoren.
- Ausrüsten mit Fehlerfall (ungültiger Slot).
- Quest annehmen und ablehnen.
- Fähigkeitswahl: Optionen erzeugen (auch KI-Fehler mit Retry), falsche Anzahl nicht absendbar bzw. 422 sichtbar, zwei offene Stufen nacheinander, Sperre danach aufgehoben.
- E2E: ein gefundenes Item ausrüsten.
- E2E: Level-up (im Testaufbau über den Spielleitermodus, `set_level`), Fähigkeiten wählen, danach wieder ein Zug.

**Akzeptanzkriterien:** Alle Aktionen sind ohne Drag-and-drop möglich. Nach einem Level-up kann die Fähigkeitswahl vollständig in der UI abgeschlossen werden, ohne API-Umweg.

**Ergebnis (S20, 2026-10-18), Phase F5 abgeschlossen:** alle Akzeptanzkriterien erfüllt, Nachweise in `docs/progress.md`. Abweichungen:
- **Backend-Ansicht `GET …/player/sheet`** (Architektur §9.2): Der Bogen braucht abgeleitete Werte (maximale Gesundheit, effektive Werte mit Quellen, Bedürfnis-Spannen, Plätze, Dingnamen), die `Actor` nicht enthält; das Frontend rechnet nichts.
- **Routen statt Seitenpanels:** `/campaigns/:id` (Abenteuer), `…/character`, `…/quests` unter `CampaignLayout` (`src/app/`) mit Navigation „Kampagne“. Features importieren sich nicht gegenseitig; deshalb zeigt `ChoiceDialog` (`src/app/`) die offene Wahl über jeder Ansicht, gesteuert über `?choose=quest_offer|ability_selection` (`src/lib/choice.ts`). Der `LockDialog` aus S19 entfällt; ein 409 `pending_choice` setzt nur den Parameter.
- **Aufschlüsselung als Popover** statt Tooltip: per Klick, Tastatur und Touch erreichbar (ein Tooltip darf nie der einzige Träger einer Information sein).
- **Aufheben in der Szene** (`POST …/things/{id}/move`, Knopf „Aufheben“ bei Gegenständen): nötig für „gefundenes Item ausrüsten“. Ablegen, Geben, Teilen und Behälter bleiben bei FP-155 (F6).
- **Quests:** Liste, Ziele (optional, erledigt), Belohnungen, Angebote annehmen/ablehnen (im Dialog und auf der Questseite). Pausieren, Aufgeben und Ziel per Hand abhaken sind „Quest-UI vollständig“ (S37).
- **Fähigkeitswahl (Basis):** Optionen erzeugen (Fehler mit Retry), Karten mit Name, Typ, Stufe, Beschreibung, `preselected` vorausgewählt, Absenden nur bei genau `required` (sonst Hinweis), 422 als Text je Regelcode mit erhaltener Auswahl, nächste Stufe folgt direkt, danach schließt der Dialog. Ausdrückliches Ablehnen (`declined`), automatisches Öffnen beim Laden, Gruppierung nach Typ: S37 (Liste unten bei F6). Gesendet wird `declined: []`; das Backend merkt sich nicht gewählte Optionen ohnehin als abgelehnt.
- **Fehler aus S19 behoben:** Der Sperren-Dialog schloss nach einer Antwort nur, wenn `POST …/quest-offers/{id}` eine leere Liste lieferte; das Backend liefert dort aber das Questbuch. Jetzt werden die offenen Angebote neu geladen.
- **E2E-Fake-KI:** Jeder generierte Ort hat einen „Iron Helm“ (Kopf). Schlüssel `zweck#wörter` antworten, wenn die neueste Nutzernachricht die Wörter enthält: „for work“ → Erzählung vom verlorenen Lamm → Questangebot „Lost Lamb {n}“. `abilities` liefert je Stufe sechs Optionen.

---

## F6 – Systeme P1

| Feld | Inhalt |
|---|---|
| **Ziel** | UI-Parität für die P1-Systeme. |
| **Umfang** | FP-142 (Party), FP-144 (Fraktionen), FP-146 (Karten mit Schnellreise), FP-148 (Favoriten), FP-150 (Weltprofil-Editor vollständig inkl. Kalender), FP-151 (Regeln & Darstellung, ohne Secrets), FP-155 (Crafting-, Handels- und Behälterdialoge), FP-156 (mobile Navigation), FP-034 (Fähigkeitsauswahl), FP-015 (Aktionsvorschläge), FP-006/007/009 (Präfixe in der Eingabe), Kalender- und Wetteranzeige (FP-070/071), FP-180 (Modul-Werkbank: Slots, kompatible Module hervorgehoben, Einbau per Klick, Tastatur und optional Drag-and-drop), FP-181 (Implantat-Slots im Charakterbogen), FP-182 (Zauberliste mit Manakosten, Wirken als Aktion, deaktiviert bei zu wenig Mana – Prüfung im Backend). |
| **Komponenten** | `features/{party,factions,map,world-profiles,settings,world-news}/*`, Dialoge in `features/adventure`; dazu Lebendige Welt (NF-14): Gerüchte und Neuigkeiten, bekannte NPC-Aufenthaltsorte (S42) |
| **Voraussetzungen** | B6. |

**Schritte**

1. Karte mit Cytoscape: Regions- und Weltansicht, nur besuchte Orte sind reisbar, Vorschau der Schnellreise mit Reisezeit.
2. Alternative Listenansicht für die Barrierefreiheit (Graphen sind für Screenreader ungeeignet).
3. Danach die Dialoge.
4. Danach die Editoren.

**Tests**

- Pro Dialog: alle Zustände, Validierungsfehler aus dem Backend.
- Karte: Listen-Alternative per Tastatur.
- E2E: Crafting, Handel, Schnellreise.

**Akzeptanzkriterien:** jede Oberfläche mit Backend-Anbindung und FP-Test; axe ohne kritische Funde.

**Risiken**

- Barrierefreiheit der Karte. Gegenmaßnahme: Die Listenansicht ist gleichwertig.


**FP-034 Fähigkeitswahl vollständig (S37), Ausbau der Basis aus S20 – nicht vergessen:**
Die Basis aus S20 bleibt die Grundlage; S37 ergänzt bis zur Parität mit Legacy (`legacy/views/index.njk` um Zeile 2541 und 6040–6455, Modal `playerAbilitySelectionModal`, `requestPlayerAbilitySelectionFlow`) und schließt FP-034 in der UI ab:
- Dialog öffnet sich von selbst, sobald eine Wahl offen ist: beim Laden einer Kampagne und wenn ein Zug oder eine Bewegung daran scheitert (Legacy `isPlayerAbilitySelectionBlockingGameplay`).
- Ablehnen je Option ausdrücklich (`declined`), abgelehnte Optionen erkennbar; abgelehnte Namen kommen nicht wieder (Backend: `declined_abilities`).
- Karten je Typ (Active/Passive/Triggered) mit Text bzw. Symbol, nicht nur Farbe; Kurz- und Langbeschreibung.
- Statusmeldungen im Dialog (Live-Region) wie Legacy `playerAbilitySelectionStatus`.
- Bekannte Fähigkeiten im Charakterbogen nach Typ gruppiert.
- Legacy-Test `player_abilities_modal_ui` (rot im Altprojekt) als UI-Test nachbauen; danach FP-034 in `feature-parity.md` mit UI-Nachweis führen.
---

## F7 – Systeme P2 und Spielleitung

| Feld | Inhalt |
|---|---|
| **Ziel** | Restliche UI-Parität. |
| **Umfang** | FP-145 (Beziehungsgraph mit Listen-Alternative), FP-147 (Story-Tools), FP-050 (NPC-Bearbeitung), FP-154 (Lorebooks), FP-157 (Tooltips), FP-160/161 (Slash-Befehle mit Autovervollständigung, sie bilden auf API-Aufrufe ab), FP-162 (Spielleitermodus, deutlich gekennzeichnet), FP-130–133 (Bilder: Anzeige, Anforderung, Upload, Jobstatus; fehlende Bilder als gestaltete Platzhalter), FP-158 (optionaler Ton, standardmäßig aus), FP-159 (Statistikseite), FP-166 (Export). |
| **Voraussetzungen** | B7. |

**Tests:** wie F6; zusätzlich Upload-Fehlerfälle und Spielleitermodus-Gating in der UI. Das Backend erzwingt das Gating ohnehin, die UI blendet die Funktionen nur aus.

**Akzeptanzkriterien:** wie F6.

---

## F8 – Qualität und Paritätsabnahme (Frontend)

| Feld | Inhalt |
|---|---|
| **Ziel** | Nachweis von Qualität, Barrierefreiheit, Responsivität und Parität. |
| **Umfang** | Vollständiger axe-Durchlauf aller Routen; Tastatur-Durchlauf; Screenshots bei 3 Breiten; Performance (Lighthouse lokal; LCP der Abenteuer-Ansicht < 2,5 s bei leerem Cache, Bundle-Größe dokumentiert); Abgleich aller UI-FP-Einträge. |
| **Voraussetzungen** | F7, B8. |

**Akzeptanzkriterien**

- Keine `serious`/`critical` axe-Funde.
- Alle UI-FP sind `MIGRATED`, `DEFERRED` oder `EXCLUDED`.
- Keine Mock-Daten im Produktions-Bundle: Prüfung auf MSW-Importe in `dist/`.
- Deutsche Übersetzung vollständig (Schlüsselgleichheit grün). Ein E2E-Durchlauf mit UI auf `de` und Kampagnensprache `en` sowie umgekehrt.
- axe, Kontrast und Screenshots (3 Breiten) für jedes registrierte Theme.

**DoD:** Abschlussbericht. Danach folgt Phase **I** (siehe [Backend-Roadmap](backend.md#i--integration-und-auslieferung-gemeinsam-mit-dem-frontend-auftrag-phase-6)).
