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
- **Verlauf nicht virtualisiert:** Es werden die letzten 200 Einträge geladen (`HISTORY_LIMIT`) und vollständig gerendert. Gemessen in S50 (F8): 200 Einträge öffnen in 0,7–1,4 s, Tippen bleibt flüssig; nicht virtualisiert.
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

**Ergebnis (S24, 2026-10-19):** Zeit und Wetter, Weltprofil-Editor, Kalender. Nachweise in `docs/progress.md`. Abweichungen und Präzisierungen:
- **Zeit und Wetter** (`GameClock` in der Szene): Datum, Uhrzeit, Tagesabschnitt, Jahr (mit Jahresname), Jahreszeit, Feiertag, Licht und Wetter mit Exposition; Namen per Index aus dem Weltkalender bzw. der Region, Zahlen und Uhrzeit per `Intl`. Kein eigenes Backend-Feld nötig.
- **Weltprofile** (`/world-profiles`, Hauptnavigation): Mitgelieferte Profile sind schreibgeschützt und werden kopiert (`/world-profiles/new?from=<id>`, Name „… (Kopie)“, ID aus dem Namen); eigene werden bearbeitet (`PUT`) oder in den Papierkorb verschoben. Der Editor zeigt jedes Feld von `WorldProfile` in Abschnitten (Allgemein mit Theme-Vorschau, Erzählvorgaben mit tonaler Skala, Spieler, Fraktionen mit Besitz/Beziehungen/Rufstufen, Kalender mit Startdatum, Regeln & Module mit Modulplatzarten, Bilder). Ein 422 steht am Feld, der Abschnitt mit Fehler ist markiert. Die Charaktervorlage wird weiter nur über „Neues Spiel → Als Weltprofil speichern“ gesetzt; der Editor übernimmt sie unverändert. Die in Architektur §9.2 genannte KI-Füllung `POST /world-profiles/{id}/fill` existiert im Backend nicht und ist nicht Teil von S24.
- **Kalender-Editor** (`CalendarEditor`): Monate, Wochentage, Jahreszeiten (mit Lichttexten), Feiertage und Tagesabschnitte; Verweise per Index als Auswahl. „Gregorianischen Kalender verwenden“ und „Von der KI erzeugen“ (ein KI-Aufruf, nur mit Fake-KI getestet) ersetzen den Entwurf, gespeichert wird erst mit dem Profil.
- **Kalender einer Kampagne** (`/campaigns/:id/calendar`, Navigation „Kalender“): derselbe Editor, `PUT …/calendar`; ohne Spielleitermodus erklärt die Seite den 403 (`errors.game_master_mode_required`).
- **Navigation:** Haupt- und Kampagnennavigation bleiben eine Zeile und scrollen auf dem Telefon seitlich; sonst schob die zusätzliche Zeile die Abenteuer-Ansicht bei 375 px aus dem Bild.
- `Field` (jetzt mit `type`) und `fieldMessages` sind nach `design/primitives` bzw. `lib/` gewandert, `profileIdOf` nach `lib/ids.ts` (zweite Verwendung).

**Ergebnis (S26, 2026-10-19):** Kampf-UI. Nachweise in `docs/progress.md`. Abweichungen und Präzisierungen:
- **Backend (additiv):** `SceneView.in_combat` und `SceneView.max_health` (Spieler und anwesende Figuren, abgeleitet wie im Charakterbogen); ohne das Maximum müsste der Client rechnen. `scene()` bekommt dafür die Charakterregeln.
- **Angriffskarten** (`AttackCard`): Würfel mit Theme-Effekt, Trefferwert, nötiger Wert, Abwehr, Treffer/Daneben (Glyphe und Text), Schaden, verbleibende Gesundheit, „Besiegt“, Flächenangriff mit Lage. Spielerangriffe folgen der Erzählung des Zugs, NPC-Angriffe dem Eintrag „Die anderen handeln“ (`npc-turn`, zugeordnet über `npc_turns.prose`). Wie Wurfkarten nur für Züge, die im offenen Tab gespielt wurden (Zugliste älterer Züge: S50).
- **Szene:** Hinweis „Im Kampf“, Lebensbalken des Spielers und jeder anwesenden Figur (`Meter`, Wert als Text). Namen von Besiegten, die nicht mehr in der Szene sind, erscheinen als ID.
- **E2E-Fake:** „I attack“ greift die erste anwesende Figur an (Platzhalter `{npc}` im `CyclingFake`, aus dem Block `<characters>` des Prompts), die im NPC-Zug zurückschlägt; der Test macht sie vorher per Spielleiter-Bearbeitung feindlich.

**Ergebnis (S28, 2026-10-19):** Gruppe, Fraktionen, NPC-Ansicht. Nachweise in `docs/progress.md`. Abweichungen und Präzisierungen:
- **Übertrag Backend (NPCs aus `npc_appear`, NPC-Level-ups PROG-9, NPC-Fertigkeiten nach `/respec_skills`)** war bereits mit B8 erledigt (B8-09, B8-03, B8-04 in S49; Tests `test_npcs_from_npc_appear_get_their_full_values_in_the_background`, `test_prog9_an_npc_level_up_brings_abilities_and_spends_its_points`, `test_an_npc_respec_without_an_answer_changes_nothing`, grün). Der Eintrag vom 2026-10-18 in `sessions.md` war veraltet; nichts neu gebaut.
- **Backend (additiv):** `GET …/actors/{id}/sheet` (derselbe `CharacterSheet` für jede sichtbare Figur, versteckte 404; neues Feld `feelings` mit Dispositionen der Figur gegenüber dem Spieler samt Schwellen-Label) und `GET …/player/standings` (Wert und erreichte Rufstufe je Fraktion; `reached_tier` aus `app/ai/context.py` nach `app/domain/story/factions.py`). Ohne beides müsste der Client Stufen und Labels ableiten.
- **NPC-Ansicht** = `CharacterPage` unter `…/characters/:actorId`, nur lesend (keine Punkte, kein Anlegen, keine Fähigkeitswahl), mit „Über“ (Beschreibung, Fraktion, Ziele, Erinnerungen) und „Gefühle dir gegenüber“ (Meter je Achse, Label als englische Weltdaten). Namen in der Szene verlinken dorthin. Punkte von Begleitern verteilen (Legacy „Apply Point Changes“) hat kein Backend-Gegenstück; nicht gebaut.
- **Gruppe** (`…/party`): Mitglieder mit Stufe, Herkunft, Gesundheit (Maximum aus der Szene) und Weg zum Bogen; Anwesende (nicht feindlich) einladen, Mitglieder entlassen; Ablehnung als Fehler.
- **Fraktionen** (`…/factions`): Ansehen mit Stufe, Ansehen setzen, Fraktion bearbeiten (dasselbe Formular wie im Weltprofil), neue Fraktion, Löschen mit Begründung bei Verweisen (`invariant_violation`).
- **Gemeinsame Formularbausteine** wandern nach `src/design/forms/` (`ListEditor`, `NumberField`, `LinesField`, `SelectField`, `FactionFields`), weil Weltprofil-Editor und Fraktionsseite sie brauchen.

**Ergebnis (S31, 2026-10-19):** Behälter, Crafting, Handel, Inventaraktionen. Nachweise in `docs/progress.md`. Abweichungen und Präzisierungen:
- **Dialoge über jeder Kampagnenansicht** wie der Wahl-Dialog: `?container=<id>`, `?craft=<modus>[&station=…][&target=…]`, `?trade=<npc>` (`src/lib/itemDialogs.ts`), angezeigt von `ItemDialogs` (`src/app/`), die Dialoge selbst in `features/items/`. So öffnen Szene (Öffnen, Benutzen, Ernten, Handeln, „Etwas herstellen“) und Charakterbogen (Öffnen, Zerlegen) dieselben Dialoge, ohne dass Features einander importieren.
- **Behälter:** verschlossen → „Wie versuchst du, es zu öffnen?“ (Probe im Backend, Wurfkarte, Begründung); ungeöffnet mit Inhaltssamen → „Öffnen“ (KI erzeugt den Inhalt); offen → Inhalt nehmen, Getragenes einlegen (ganze Stapel; Teilmengen vorher im Inventar abteilen).
- **Crafting:** Modus, Werkplatz bzw. Ziel, Zutaten (Getragenes und was hier liegt), Absicht, Art, Notizen; Ergebnis mit Begründung, Wurfkarte, Erzählung, Dauer, „Hergestellt“ und „Verbraucht“. KI-Ausfall behält die Auswahl.
- **Handel:** Preise und Bestand vom Backend, Mengen je Zeile, Feilschen mit Wurf und Antwort, Abschluss mit Abrechnung vom Backend; „Weniger annehmen und handeln“ bei `merchant_insufficient_funds`; ein verweigernder Händler beendet die Sitzung im Backend (kein `conclude` danach), sonst beendet „Gehen“ sie. **Keine eigenen Summen im Dialog** (Legacy zeigte laufende Summen): Werte rechnet nur das Backend; der Spieler sieht Stückpreise, Geldbeutel und die Abrechnung.
- **Inventar:** Anzahl, Ablegen, Geben an Anwesende, Abteilen, Stapel zusammenlegen (gleicher Name), Öffnen, Zerlegen. `RollCard` nach `src/design/game/`, `RefusalError` nach `design/primitives` (zweite Verwendung). `Dialog` hat `wide`.
- **E2E-Fake:** Crafting gelingt immer (triviale Probe) und macht eine „Twig Whistle“; der erste Handel füllt den Bestand mit einem Honigglas auf und kauft das Brot des Startpakets. Ein Behälter für den E2E kommt über das Spielleiter-Werkzeug `import_item`, weil der Ortsgenerator keine Behälter anlegt.

**Ergebnis (S33, 2026-10-19):** Modul-Werkbank, Implantate, Zauber. Nachweise in `docs/progress.md`. Abweichungen und Präzisierungen:
- **Backend (additiv):** `CharacterSheet.spells` (Zauber mit Kosten aus der Formel und `affordable` aus dem Manabalken) und `CharacterSheet.implant_capacity`; ohne beides müsste der Client Kosten berechnen und Mana vergleichen.
- **Zauber:** Liste im Bogen mit Stufe, Kosten, Wirkung; „Wirken“ ist eine Aktion: Der Knopf öffnet die Abenteuer-Ansicht mit dem Entwurf „Ich wirke …“ (`?action=`, `src/lib/actionDraft.ts`), der Spieler sendet ihn; bei zu wenig Mana ist der Knopf gesperrt (`aria-disabled`) mit Hinweis, das Backend prüft im Zug erneut. Der Verlauf zeigt „Du wirkst … (n Mana)“ bzw. „Zu wenig Mana …“ (`SpellLine`). Der Entwurf steht in der UI-Sprache; er ist editierbar.
- **Implantate:** Plätze mit „belegt von Kapazität“, Ausbauen, Einbauen getragener Implantate; Ablehnungen über `slots_full` u. a. Bei NPCs nur lesend.
- **Werkbank** (`?workbench=<id>`, `WorkbenchDialog` in `features/items/`): Plätze mit eingebautem Modul oder „frei“, lose Module in Reichweite; passende sind hervorgehoben und per Knopf einbaubar, unpassende sagen „Kein freier Platz für …“; Ziehen auf einen freien Platz ist optional (natives Drag-and-drop). Eingebaute Module erscheinen im Inventar nur unter ihrem Basis-Item („Module: …“, Knopf „Module (1/2)“).
- **E2E-Fake:** „I study the scroll“ lehrt „Spark“, „I cast“ wirkt ihn; Mana, Gewehr, Modul und Implantat kommen über Spielleiter-Werkzeuge (`set_need`, `import_item`).

**Ergebnis (S37, 2026-10-19):** Fähigkeitswahl vollständig, Präfixhilfe, Aktionsvorschläge, Quest-UI vollständig, Prompt-Guidance, „Regeln & Darstellung“. Nachweise in `docs/progress.md`. Abweichungen und Präzisierungen:
- **FP-034 vollständig** (Liste oben): Der Dialog öffnet sich beim Laden einer Kampagne mit offener Wahl selbst (`CampaignLayout`, einmal pro Laden; geschlossen öffnen ihn Bogen oder ein blockierter Zug). Ausdrückliches Ablehnen je Option (`declined`, durchgestrichen, „Abgelehnt“, nicht wählbar). Karten mit Typ als Symbol und Text (`AbilityType`, `design/game/`) sowie Kurz- und Langbeschreibung. Eine dauerhafte Live-Region meldet Erzeugen, Zählstand, Speichern und „Für Stufe … gelernt“. Bekannte Fähigkeiten im Bogen nach Typ gruppiert. Der rote Legacy-Test `player_abilities_modal_ui` prüfte Quelltext per String-Suche (TI-13); nachgebaut ist sein **Verhalten**: modelloses Fähigkeiten-Panel an der Eingabe, Klick setzt `[Name]` an die Cursorposition, Taste „A“ öffnet es außer beim Tippen.
- **Präfixhilfe:** entspricht den Präfixen des Backends (`#`, `?`; im Spielleitermodus `!`, `!!`, `@`, `@@`, `@@@`, `<N>`, `<f>`). Legacy `/` (Slash-Befehle) kommt mit S47; `\` (Prompt ohne Kontext) gibt es im Backend nicht.
- **Aktionsvorschläge:** Knopf „Aktionen vorschlagen“ an der Eingabe, Dialog mit drei Vorschlägen; die Wahl spielt den Zug (wie Legacy „submit as your next turn“).
- **Quests:** pausieren/fortsetzen, Ziel per Hand erledigen, aufgeben mit Bestätigung; **Quest bearbeiten** über neuen Backend-Endpunkt `PUT …/quests/{id}` (ganze Quest inkl. geheimer Notizen und Belohnungen, darum nur im Spielleitermodus, 403 sonst; atomar ersetzt und wie jede Änderung geprüft). Für saubere OpenAPI-Namen heißen die Quest-Klassen `QuestDispositionChange`/`QuestDispositionReward` (kollidierten mit den gleichnamigen KI-Änderungsschemas; Klassennamen werden nicht gespeichert, keine Migration).
- **„Regeln & Darstellung“** (`/campaigns/:id/rules`): Theme dieser Kampagne (`CampaignThemeSelect` nach `design/theme/`), Notizen für den Erzähler (FP-025), alle `CampaignRules` als generisches Formular nach dem Typ der Werte (Schalter, Zahlen, Formeln, Gruppen), Beschriftungen für jedes Feld in `en`/`de`, 422 am Feld. Server- und Anbieter-Einstellungen bleiben in `.env`.
- **E2E-Fake:** `#wörter` werden nur im `<playerAction>`- bzw. `<narration>`-Block des Prompts gesucht (vorher passte „lost lamb“ auch auf den Questnamen im Spielzustand späterer Züge, so dass jeder Zug ein neues Angebot brachte); `suggestions` liefert drei Vorschläge.

**Ergebnis (S39, 2026-10-19), Meilenstein:** Regions- und Weltkarte, Listen-Alternative, Favoriten, Schnellreise. Nachweise in `docs/progress.md`. Abweichungen und Präzisierungen:
- **Neue Abhängigkeit `cytoscape@3.34.3`** (Architektur §4 sah Cytoscape vor): per dynamischem Import, Farben aus den Tokens des aktiven Themes zur Laufzeit (`getComputedStyle`), Zustände zusätzlich über Form (Stern hier, Raute Favorit, gestrichelt unerkundet). Wo kein Canvas da ist (jsdom), bleibt die Liste allein.
- **Listen-Alternative** (Schritt 2): Die Karte ist `aria-hidden`; die Liste darunter enthält jeden Ort mit Zustand (hier, Favorit, unerkundet, nicht besucht), seinen Wegen mit Dauer und den Aktionen „Reisen“ und „Favorit“. Ein Klick auf einen Knoten setzt den Fokus auf seinen Listeneintrag.
- **Schnellreise:** nur zu besuchten Orten; erst Vorschau vom Backend (Weg und Dauer), dann Reise; danach die Abenteuer-Ansicht. Ablehnungen über Regelcodes (`no_route`, `not_visited`, …). Begleiter wählen (`companion_ids`) gibt es nicht; die Gruppe reist ohnehin mit.
- **Seite `/campaigns/:id/map`** mit Reitern Region, Welt, Favoriten (Legacy: drei Tabs). Die Weltkarte öffnet die Karte einer Region. Favoriten sammeln die Lieblingsorte aller besuchten Regionen (je eine Regionsabfrage). Kontextmenü und Ausgänge per Shift-Drag (Legacy FP-066) sind Spielleiter-Werkzeuge und folgen mit S47 (Ortsbearbeitung).

**Ergebnis (S42, 2026-10-19), Meilenstein:** Weltgeschehen. Nachweise in `docs/progress.md`. Abweichungen und Präzisierungen:
- **Backend (additiv):** `GET …/world-news` (`app/application/world_news.py`): Einträge, die der Spieler kennt — Kommen und Gehen, das er sah (`npc-arrived`, `npc-departed`), die Berichte `while-away` und die Offscreen-Ereignisse, von denen diese Berichte erzählen (`heard`); ein Offscreen-Ereignis, von dem niemand erzählte, bleibt unbekannt. Dazu die letzten Sichtungen (`Actor.last_seen`, nicht der wahre Ort) und die Namen der genannten Figuren und Orte.
- **„Gerüchte“** sind im Backend kein eigenes System: Die Seite zeigt „bei deiner Rückkehr gehört“ (aus Berichten) getrennt von „gesehen“. Ein Gerüchtesystem (Hörensagen über Orte, die der Spieler nie betrat) wäre eine neue Funktion.
- **Seite „Neuigkeiten“** (`/campaigns/:id/news`): Neuigkeiten neueste zuerst mit Ort und Spielzeit (Monat und Tag aus dem Kalender wie `date_of`, Uhrzeit per `Intl`), „Zuletzt gesehen“ mit Weg zum Charakterbogen. Der Bericht „während du weg warst“ ist im Verlauf und auf der Seite ein ganzer Satz (`WhileAwayText`, `design/game/`; Namen per ID, Aufzählung per `Intl.ListFormat`), nicht mehr das JSON des Backends.

**Abschluss F6 (2026-10-19):** alle Sessions S24, S26, S28, S31, S33, S37, S39, S42 abgeschlossen. Akzeptanzkriterien: jede Oberfläche mit Backend-Anbindung und FP-Test (siehe `feature-parity.md`: FP-142, FP-143, FP-144, FP-146, FP-148, FP-150, FP-151, FP-155 jetzt MIGRATED; FP-034, FP-070/071, FP-095–097, FP-180–182 mit UI-Tests); axe ohne serious/critical bei 375/768/1280 px in allen neuen E2E-Tests; Dialoge mit allen Zuständen und Backend-Validierungsfehlern; Karte mit Listen-Alternative per Tastatur (`[FP-146] [FP-065] [FP-148] the map: …`); E2E je Kernablauf (Kampfrunde, Crafting, Handel, Behälter, Modul einbauen, Zauber wirken, Schnellreise, NPC-Neuigkeiten). Offen nach F6: Kontextmenü und Ausgänge ziehen auf der Karte (S47).

**Nachtrag F6 (2026-10-19, auf Wunsch des Nutzers nach der Paritätsprüfung):** Bedürfnisleisten (Nahrung, Ausdauer, Ruhe, Mana) auch in der Abenteuer-Ansicht (FP-039); Seltenheit in Mechanik (Attributboni nach Seltenheit und Stufe wie Legacy) und Darstellung (Token `--rarity-*` je Theme, Farbe plus Symbol plus Text) (FP-080); Ortshierarchie sichtbar (Regionspfad in der Szene, verschachtelte Weltliste, Regionen darin) (FP-061); Weltbearbeitung in der Karte: Wege zu bekannten oder neuen Orten (Zimmer hier, Region darin) anlegen und entfernen, im Spielleitermodus Orte und Regionen bearbeiten und Orte löschen (FP-063, FP-074). Kontextmenü und Ziehen auf dem Graphen bleiben in S47; die Liste deckt dieselben Aktionen per Tastatur ab. Teil 2: Anzahl der Boni nach Seltenheit; Quest-Zeitlimits über Countdown-Tracker (Tracker im Erzählkontext, Panel in der Szene, Restzeit an der Quest); Item-Details aus jeder Ansicht (FP-157 für Items vorgezogen aus S48).
---

## F7 – Systeme P2 und Spielleitung

| Feld | Inhalt |
|---|---|
| **Ziel** | Restliche UI-Parität. |
| **Umfang** | FP-145 (Beziehungsgraph mit Listen-Alternative), FP-147 (Story-Tools), FP-050 (NPC-Bearbeitung), FP-154 (Lorebooks), FP-157 (Tooltips), FP-160/161 (Slash-Befehle mit Autovervollständigung, sie bilden auf API-Aufrufe ab), FP-162 (Spielleitermodus, deutlich gekennzeichnet), FP-130–133 (Bilder: Anzeige, Anforderung, Upload, Jobstatus; fehlende Bilder als gestaltete Platzhalter), FP-158 (optionaler Ton, standardmäßig aus), FP-159 (Statistikseite), FP-166 (Export). |
| **Voraussetzungen** | B7. |

**Tests:** wie F6; zusätzlich Upload-Fehlerfälle und Spielleitermodus-Gating in der UI. Das Backend erzwingt das Gating ohnehin, die UI blendet die Funktionen nur aus.

**Akzeptanzkriterien:** wie F6.

### Ergebnis (S47, S48, 2026-10-19)

- **Spielleitermodus (FP-162):** Ist er an, steht auf jeder Kampagnenansicht ein Banner (Glyphe ⚙ plus Text, Rand in Warnfarbe) mit Link zu „Regeln & Darstellung“; der Navigationseintrag „Spielleitung“ erscheint nur dann. Ohne Modus fehlen Navigationseintrag, Banner, Spielleiter-Befehle in der Autovervollständigung, die Reiter „Mysterien“ und „Plotnotizen“ und die Bearbeitung; die Seite selbst erklärt nur, wie man den Modus einschaltet. Das Backend antwortet ohnehin mit 403 (im E2E geprüft).
- **Spielleiter-Seite** `features/game-master/`: alle 14 Werkzeuge von `POST …/admin/commands` als Formular (Eingaben je Werkzeug, `import_item` als JSON, `teleport_thing` mit `art:id`), alle NPCs mit Ort (FP-161 `/list_npcs`), NPC-Bearbeitung (FP-050) als Dialog `?npc=`, auch vom Charakterbogen einer Figur aus. Der Editor schickt nur geänderte Felder (Teil-Update), Feldfehler (422) erscheinen am Feld.
- **Slash-Befehle (FP-160–162):** `lib/slashCommands.ts` (Tabelle, Parser, Vervollständigung; nur IDs, Namen und Zahlen als Argumente) und `features/adventure/useSlashCommand.ts` (Ausführung). Das Eingabefeld zeigt beim Tippen des Namens eine Listbox (`aria-autocomplete`, `aria-activedescendant`; Pfeile, Tab, Enter, Escape). Info-Befehle antworten aus der Szene (`/weather`, `/vehicle_status`), aus `admin/npcs` (`/locate`) oder öffnen die antwortende Ansicht (`/calendar_info`, `/world_outline`, `/scheduled`, `/scene_summaries`, `/plot_analysis`, `/list_npcs`); `/export_history` lädt Markdown herunter. Ein Slash-Befehl wird nie zu einem Zug.
- **Story-Tools (FP-147), Export (FP-166):** `/story` mit Reitern Einträge (Filter der geladenen Geschichte, nur Anzeige), Szenenzusammenfassungen und geplante Ereignisse (Suche im Backend), Mysterien und Plotnotizen (Spielleitermodus), `?tab=` für Befehle; darunter Download als Markdown oder JSON.
- **Lorebooks (FP-154):** `/lorebooks`: SillyTavern-Datei importieren (der Client prüft nur, dass es ein JSON-Objekt ist), Einträge lesen, an/aus, entfernen.
- **Beziehungsgraph (FP-145):** `/relationships` mit Cytoscape-Graph (gerichtet, `aria-hidden`) und gleichwertiger Liste (ausgehende und eingehende Beziehungen, Link zum Bogen). Dafür neu im Backend `GET …/relationships` (additiv, Architektur §9.2).
- **Karte (FP-066, Übertrag aus S39):** Der Graph ist nach `design/game/Graph.tsx` gewandert (Karte und Beziehungen). Rechtsklick auf einen Ort öffnet ein Menü (Reisen, Favorit, Weg anlegen); Umschalt + Ziehen von Ort zu Ort öffnet den Weg-Dialog mit vorgewähltem Ziel. Beides ist Zusatz; die Liste bietet alles per Tastatur.
- **Debug-Ansicht (Übertrag):** „Debug-Details zeigen“ in den Einstellungen; dann stehen unter jedem in diesem Tab gespielten Zug die verworfenen Vorschläge mit Code, Grund und Inhalt.
- **Bilder (FP-130–133, FP-156):** `design/game/Picture.tsx` zeigt das Bild oder einen gestalteten Platzhalter (gestrichelter Rahmen, Glyphe je Art) als Knopf; er öffnet den Bilddialog `?picture=<art>:<id>` (`app/PictureDialog.tsx`, Lightbox) mit „Bild malen lassen“ (nur mit Bild-Provider, `GET /images/status`), Jobstatus per Polling (1,5 s, `interrupted` nach einem Neustart erklärt) und Upload (Größe und Typ schon vor dem Senden geprüft, 413/415/422 des Backends übersetzt). Bilder an Bogen, Szene (Ort, Figuren, Ausgänge), Beziehungen, Fraktionen und Item-Details. Dafür neu `ExitView.image_id` (additiv). Die E2E-Fake-KI malt eine 1×1-PNG.
- **Tooltips (FP-157):** `design/game/EntityTooltip.tsx` an Figuren und Wegen der Szene; Inhalt wird beim Öffnen geladen.
- **Statistik (FP-159):** `/stats` mit Grunddaten, Gesundheit und Bedürfnissen, Punktepools, Attributen, Skills, Fähigkeiten je Typ und Zustand; ein offenes Maximum („infinity“) heißt „keine Grenze“.
- **Ton (FP-158):** „Ton abspielen, wenn die Erzählung fertig ist“ (standardmäßig aus); ein kurzer Web-Audio-Klang, keine Datei, keine neue Abhängigkeit.

**Abweichungen (begründet):**
- Zwei additive Backend-Änderungen (`GET …/relationships`, `ExitView.image_id`): Ohne sie bräuchte der Graph einen Aufruf je Figur bzw. die Szene ein Bild pro Ausgang über einen fehlenden Endpunkt.
- Tooltips hängen an Namen außerhalb der Erzählung (Szene), nicht an Namen im Erzähltext: Wie Legacy `chat.js` sie genau auslöst, ist UNBEKANNT; den Erzähltext nach Namen zu durchsuchen wäre Textauswertung, die die UI vermeidet.
- Die Platzhalter zeigen keine Initialen: Text im Bildknopf, der nicht zum Namen „Bild von …“ passt, ist ein axe-Fund (`label-content-name-mismatch`).
- Bildjobs überstehen einen Neustart seit B8-12 (Übertrag S48 war im Backend schon erledigt); die UI erklärt `interrupted`.
- Fahrzeug-Generierung (Übertrag) ist seit B8-08 Teil der Regionsgenerierung ohne eigene Oberfläche; Story-Teleport (Übertrag) ist das Werkzeug `teleport` (B8-15), erreichbar über die Spielleiter-Seite und `/teleport`.

---

## F8 – Qualität und Paritätsabnahme (Frontend)

| Feld | Inhalt |
|---|---|
| **Ziel** | Nachweis von Qualität, Barrierefreiheit, Responsivität und Parität. |
| **Umfang** | Vollständiger axe-Durchlauf aller Routen; Tastatur-Durchlauf; Screenshots bei 3 Breiten; Performance (Lighthouse lokal; LCP der Abenteuer-Ansicht < 2,5 s bei leerem Cache, Bundle-Größe dokumentiert); Abgleich aller UI-FP-Einträge. Dazu die Überträge aus `sessions.md` S50 (Entscheidung des Nutzers, 2026-10-19: sie gehören zu F8, obwohl sie kleine Funktionen und additive Backend-Änderungen sind); Papierkorb leeren entfällt, der Nutzer leert `DATA_DIR/trash` selbst. |
| **Voraussetzungen** | F7, B8. |

**Akzeptanzkriterien**

- Keine `serious`/`critical` axe-Funde.
- Alle UI-FP sind `MIGRATED`, `DEFERRED` oder `EXCLUDED`.
- Keine Mock-Daten im Produktions-Bundle: Prüfung auf MSW-Importe in `dist/`.
- Deutsche Übersetzung vollständig (Schlüsselgleichheit grün). Ein E2E-Durchlauf mit UI auf `de` und Kampagnensprache `en` sowie umgekehrt.
- axe, Kontrast und Screenshots (3 Breiten) für jedes registrierte Theme.

**DoD:** Abschlussbericht. Danach folgt Phase **I** (siehe [Backend-Roadmap](backend.md#i--integration-und-auslieferung-gemeinsam-mit-dem-frontend-auftrag-phase-6)).

### Ergebnis (S50, 2026-10-19)

**Abnahme (Nachweise in `frontend/e2e/quality.spec.ts`, alle grün):**
- **axe, Überlauf, Screenshots:** jede Route der App (26 Bildschirme: Kampagnenliste, neues Spiel, Abenteuer, Charakter, NPC-Bogen, Karte, Neuigkeiten, Gruppe, Fraktionen, Quests, Beziehungen, Story-Tools, Lorebooks, Statistik, Spielleitung, Kalender, Regeln, Spielstände, Weltprofile mit Auswahl/Kopie/mitgeliefert, Einstellungen, Diagnose, 404) in **jedem registrierten Theme** (`fantasy`, `cyberpunk`, `journal`) bei 375, 768 und 1280 px: keine `serious`/`critical`-Funde, kein waagerechter Überlauf, Screenshots unter `test-results/screens/<theme>/`. Kontrast und Pflicht-Tokens je Theme weiter in `design.spec.ts`; neu als Paar `--accent-action` auf `--surface-raised` (Würfel der Wurfkarte, 6,1–12,1:1).
- **Deutsch vollständig:** Schlüsselgleichheit (`[NF-12] de and en catalogs have the same keys`); jeder Vitest-Test scheitert an einem angefragten, aber fehlenden Schlüssel (`src/test/setup.ts`); E2E jede Route auf Deutsch ohne Konsolenwarnung „i18n: missing“ und ohne axe-Fund; E2E UI `de` mit Kampagne `en` und umgekehrt (Erzählung mit `lang` der Kampagne, UI in ihrer Sprache).
- **Tastatur:** Kampagnenliste und Abenteuer-Ansicht je 25 bzw. 45 Tab-Schritte, jeder mit sichtbarem Fokus; Spielen, Zug und Bewegung nur per Tastatur.
- **Keine Mocks im Bundle:** `scripts/check-dist.mjs` bricht bei `[MSW]` oder `mockServiceWorker` in `dist/` ab (Test `[TI-07] finds MSW in the bundle`).
- **Parität:** alle UI-Zeilen in `feature-parity.md` §9 und §10 sind MIGRATED mit Frontend-Test oder DEFERRED/EXCLUDED mit Begründung (FP-167 bekam dabei seinen UI-Test); NF-12 MIGRATED.

**Performance:**
- Bundle (Produktions-Build): Screens außer Kampagnenliste und Abenteuer laden bei Bedarf (`lazy` im Router). Erstladung 11 Dateien, 638 kB roh / 202 kB gzip (JS und CSS); vorher ein Hauptchunk mit 770 kB / 231 kB gzip. Größter Startchunk 191 kB (56 kB gzip). Cytoscape (435 kB / 138 kB gzip) nur auf Karte und Beziehungsgraph. Die Warnung „Chunk über 500 kB“ ist weg. Schriften je Theme nur für das aktive Theme.
- Lighthouse (`npm run lighthouse`, Produktions-Build über `vite preview`, Backend mit Fake-KI, leerer Cache):

  | Seite (Profil) | Performance | Barrierefreiheit | Best Practices | LCP | FCP | TBT | CLS |
  |---|---|---|---|---|---|---|---|
  | Kampagnenliste (Desktop) | 100 | 100 | 100 | 638 ms | 638 ms | 0 ms | 0,007 |
  | Kampagnenliste (Mobil) | 89 | 100 | 100 | 2765 ms | 2765 ms | 0 ms | 0,089 |
  | **Abenteuer (Desktop)** | 100 | 100 | 100 | **731 ms** | 527 ms | 0 ms | 0,012 |
  | Abenteuer (Mobil) | 87 | 100 | 100 | 3340 ms | 2636 ms | 0 ms | 0,076 |

  Beobachtet (ohne Drosselung) liegt das LCP der Abenteuer-Ansicht bei rund 270 ms. **Mobil (simuliertes langsames 4G, 4× CPU) wird das Budget von 2,5 s nicht erreicht.** Ursache laut Bericht: eine SPA muss rund 200 kB gzip JS laden, bevor Daten und Text kommen; Codesplitting brachte im Mobilprofil kaum etwas. Das Budget gilt im Skript deshalb für das Desktop-Profil (lokale Einzelnutzung); Mobil wird berichtet. Entscheidung des Nutzers (2026-10-20): Das LCP-Budget gilt für das Desktop-Profil; der Mobilwert wird nur berichtet.
- Verlauf: gemessen mit 200 Einträgen (`HISTORY_LIMIT`): öffnet in 0,7–1,4 s inklusive Laden (je nach Last der Maschine), Taste bis nächstes Bild 9–17 ms; Grenze im Test 3 s bzw. 100 ms. **Nicht virtualisiert**, die Messung verlangt es nicht.

**Überträge (S50):**
- `awaiting_input` ohne englischen Satz: `subject` (Fertigkeit) und `prompt` (Grund bzw. Frage der KI); die UI formuliert (`adventure.awaiting.rollFor`), der KI-Text steht mit `lang` der Kampagne.
- Kampagne umbenennen: Dialog an der Kampagnenkarte (`PATCH`), Feldfehler am Feld.
- Abbruch von `…/move`: Backend bricht ab, wenn der Client die Anfrage schließt; die UI zeigt den Schritt der Generierung (`progress_id`) und „Reise abbrechen“.
- Wurfkarten älterer Züge: `GET …/turns?limit=` (Backend); verknüpft über `entry_id` am Zug bzw. NPC-Zug.
- Papierkorb leeren entfällt (Entscheidung des Nutzers).

**Unterwegs gefunden und behoben:**
- axe `label-content-name-mismatch` auf der Karte (Knopf „Weg hinzufügen“ bzw. „Region bearbeiten“, deren Name den sichtbaren Text nicht am Stück enthielt), auf Deutsch an jedem Ort.
- Seiten ohne `h1`: Weltprofil-Editor ohne Quelle und mitgeliefertes (schreibgeschütztes) Profil.
- 22 Pydantic-Feldfehlertypen (`less_than_equal` u. a.) fehlten im Katalog; die deutsche UI zeigte die englische Meldung.
- Wurfkarten über den Text verknüpft: bei wiederholter Erzählung landete die Karte an mehreren Einträgen.
- Cytoscape verwarf die Schriftart der Karte (einfache Anführungszeichen im Token).
- Ein Komponententest hing an einer festen Wartezeit von 50 ms (neues Spiel), jetzt vom Test freigegeben.

**Abweichungen (begründet):**
- Additive Backend-Änderungen trotz „keine neuen Features“, wie vom Nutzer für die Überträge entschieden: `GET …/turns`, `AwaitingInput.subject`, `entry_id` an Zug und NPC-Zug, Abbruch von `…/move`.
- LCP-Budget im Desktop-Profil statt im Mobilprofil (siehe oben). Entscheidung des Nutzers (2026-10-20): Das LCP-Budget gilt für das Desktop-Profil; der Mobilwert wird nur berichtet.
- Neue Dev-Abhängigkeit `lighthouse` (freigegeben, Architektur §4).

