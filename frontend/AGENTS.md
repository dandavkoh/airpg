# frontend/AGENTS.md – Regeln für das Frontend

> React/TypeScript-Frontend des Spiels. Befehle: §10.
> Übergeordnete Regeln: [/AGENTS.md](../AGENTS.md). Architektur: [docs/architecture.md](../docs/architecture.md) §5 und §9.

## 1. React und TypeScript

- React 18 mit Funktionskomponenten und Hooks.
- TypeScript `strict`, `noUncheckedIndexedAccess`. Kein `any`; `unknown` plus Narrowing an Grenzen.
- Eine Komponente pro Datei, Dateiname = Komponentenname. Hooks heißen `useXyz`.
- API-Typen werden **nur** aus `src/api/schema.d.ts` bezogen (generiert). Fachliche Typen nicht von Hand duplizieren.

## 1a. Internationalisierung

- Die Bibliotheken sind **i18next** und **react-i18next**. Kataloge liegen unter `src/i18n/locales/<lang>/<namespace>.json`, Englisch (`en`) ist Quelle und Fallback, Deutsch (`de`) kommt als zweite Sprache.
- **Keine fest eingebauten UI-Texte** in Komponenten, auch nicht in `aria-label`, `title`, `alt` oder Platzhaltern. Ein Lint-Check bzw. Test findet Zeichenketten-Literale in JSX.
- Fehlertexte werden über den `code` der API übersetzt (`errors.<code>`). Der `title` des Backends dient nur als Fallback. Feldfehler (422) über ihren `type` (`fieldErrors.<type>`, Pydantic-Typ oder Regelcode), `msg` als Fallback.
- Datum, Zahl und relative Zeit werden nur über `Intl` formatiert, mit der aktiven UI-Sprache. Die Spielzeit wird aus `{day_index, minute}` und den Kalenderdaten der Welt formatiert, nie aus Strings der KI.
- Spieltexte aus der Kampagne (Erzählung, Namen) werden **nicht** übersetzt, sie sind bereits in der Kampagnensprache. Die UI setzt `lang="<kampagnensprache>"` auf Erzählcontainer für Screenreader und Silbentrennung.
- Für Plural, Geschlecht und Satzbau gilt die ICU-Pluralisierung von i18next. Sätze werden nicht aus Fragmenten zusammengesetzt.
- Ein Test prüft, dass alle `de`-Schlüssel auch in `en` existieren und umgekehrt. Fehlende Übersetzungen fallen auf Englisch zurück und werden in der Entwicklung gewarnt. Jeder Vitest-Test scheitert,, wenn er einen Schlüssel anfragt, den kein Katalog hat (`src/test/setup.ts`); offene Mengen mit bewusstem Ersatz sind nur `slots.*` (Slots kommen aus der Welt, ihr Weltname steht ein) und `*.refused.*` (unbekannter Regelcode → übersetztes „nicht möglich“). Ein `aria-label` enthält den sichtbaren Text am Stück (axe `label-content-name-mismatch`), in jeder Sprache.

## 2. Vite und Tailwind CSS

- Vite mit Dev-Proxy `/api` → Backend. Keine Umgebungsvariable mit Backend-Secrets. `VITE_*` nur für öffentliche Werte, etwa die Build-Version.
- Tailwind nutzt das Preset aus `src/design/`. Farben, Abstände und Radien kommen **nur** aus Tokens. Keine Hex-Werte und keine willkürlichen Werte (`[13px]`) in Komponenten, außer mit begründetem Kommentar.
- Kein CSS-in-JS. Komponenten-spezifisches CSS nur in seltenen Fällen über `@layer components`.

## 3. Komponentenstruktur

```
src/app/        Router, Provider, AppShell, ErrorBoundary
src/api/        client.ts, sse.ts, schema.d.ts (generiert), queries/<bereich>.ts
src/design/     semantische Tokens, tailwind-preset, primitives/, effects/, forms/ (Formularbausteine: ListEditor, NumberField, LinesField, SelectField, FactionFields), game/ (Spielanzeigen in mehreren Features: RollCard, AbilityType, WhileAwayText, Graph (Cytoscape mit Kontextmenü und Umschalt-Ziehen), Picture (Bild oder Platzhalter, öffnet `?picture=`), EntityTooltip, GmBadge; `Picture`/`EntityTooltip` lesen über `api/queries`), preferences/ (`usePreference`: Ton, Debug-Details)
src/themes/     ein Ordner pro Theme (tokens.css, Schriften, Texturen, theme.ts) + index.ts (Registry)
src/features/<bereich>/  Bildschirme + bereichsspezifische Komponenten + Hooks
src/i18n/       i18next-Setup, locales/en, locales/de
src/lib/        reine Hilfsfunktionen (ohne React)
```

- `features/*` dürfen `design`, `api` und `lib` nutzen, aber nicht untereinander importieren. Dialoge, die mehrere Ansichten öffnen, hängen im `CampaignLayout` (`src/app/`) und öffnen per Suchparameter: `?choose=` (`lib/choice.ts`), `?container=`, `?craft=`, `?trade=`, `?workbench=` (`lib/itemDialogs.ts`), der Bilddialog `?picture=` (`lib/pictureDialog.ts`, `app/PictureDialog.tsx`); ein Aktionsentwurf für die Abenteuer-Ansicht per `?action=` (`lib/actionDraft.ts`). Gemeinsames wandert nach `design` oder `lib`, sobald es **zweimal** gebraucht wird, nicht vorher.
- Bildschirme außer Kampagnenliste und Abenteuer-Ansicht lädt der Router bei Bedarf (`lazy` in `src/app/App.tsx`). Komponententests warten deshalb mit `findBy…` auf das erste Element (Zeitlimit 3 s in `src/test/setup.ts`).
- Jede Oberfläche hat eine definierte Verantwortlichkeit, eine Datenquelle (Query-Key) und die Zustände Laden, Fehler, leer und Erfolg.
- Keine Platzhalter-Bildschirme ohne echte Funktion.

## 4. Designsystem

- **Themes (Architektur §5.1):** Das Aussehen hängt am Setting. `data-theme="<id>"` am `<html>`-Element wählt das Theme, wie Dark/Light-Mode. Erste Themes: `fantasy`, `cyberpunk`, `journal` („Tagebuch“).
  - Komponenten nutzen **nur semantische Tokens** (Rollen wie `--surface-reading`, `--accent-action`, `--accent-ai`, `--font-narrative`), nie Farbwerte, nie Theme-Namen. Kein `if (theme === …)` in Features.
  - Ein Theme ist ein Ordner `src/themes/<id>/` (`tokens.css` mit allen Pflicht-Tokens, eigene Schriften und Texturen, `theme.ts` mit Manifest und gewählten Effekt-Varianten) plus eine Zeile in `src/themes/index.ts`. Entfernen: Ordner und Zeile löschen. Sonst ändert sich nichts.
  - Animationen mit Bedeutung (Erscheinen der Erzählung, Würfel, Hervorhebung) sind Varianten in `src/design/effects/`; ein Theme wählt Varianten, es bringt keinen eigenen Komponenten-Code mit.
  - Jedes registrierte Theme durchläuft automatisch denselben Test: alle Pflicht-Tokens, Kontrast ≥ 4,5:1, axe auf `/_design`.
  - Theme-Wahl: Überschreibung pro Kampagne (Präferenz) vor Weltprofil (`ui_theme`, optional; `theme` ist dort das erzählerische Thema) vor App-Standard (Einstellungen, Standard `fantasy`). Unbekannte IDs fallen still auf den App-Standard zurück.
- **Pflicht-Tokens:** Die verbindliche Liste steht in `src/design/tokens.ts` (`REQUIRED_TOKENS`), ebenso die Text-Paare mit Kontrastpflicht (`TEXT_PAIRS`). Farben sind deckende Hex-Werte, nur `--surface-overlay` darf durchscheinen. `src/design/theme.css` ist das Tailwind-„Preset“: Klassen wie `bg-surface-raised`, `text-accent-ai`, `font-narrative`, `rounded-md`, `shadow-raised` zeigen auf die Tokens. Die Standardpalette von Tailwind ist entfernt (`bg-red-500` gibt es nicht).
- **Lint-Regel:** In `src/**` (außer `src/themes/**`) sind Farbwerte (Hex, `[#…]`, `rgb()`, `oklch()` …) und Theme-Namen als Literale verboten. Die Theme-Namen liest `eslint.config.js` aus den Ordnern unter `src/themes/`.
- **Charakter der Themes** (in jedem Theme haben Ergebnisgrade eigene semantische Farben **plus** Glyphe und Text, nie nur Farbe):

| Theme | Charakter | Effekte (Text / Hervorhebung / Würfel) |
|---|---|---|
| `fantasy` | dunkle, warme Flächen (Nacht und Tinte), Pergament für Lesebereiche, Glut und Gold für Aktionen, Arkan-Violett für KI-Status, feine Papierkörnung als Hintergrund | `ink` / `glow-arcane` / `dice-ink` |
| `cyberpunk` | dunkle Bildschirmflächen, Cyan-Neon für Aktionen, Magenta für Hervorhebungen, Violett für KI, harte Kanten, Scanlines nur als Hintergrund | `typewriter` / `glow-neon` / `dice-digital` |
| `journal` („Tagebuch“) | helles Papier, Notizbuchseite für die Erzählung, blaue Tinte für Aktionen, runde Ecken wie Nachrichtenblasen, Punktraster als Hintergrund; Handschrift nur in Überschriften | `message` / `marker` / `dice-phone` |

- **Typografie:** je Theme drei Rollen: eine lesestarke Schrift für Erzähltext, eine Display-Schrift nur für Überschriften und eine UI-Schrift mit tabellarischen Ziffern für Werte (`font-variant-numeric: tabular-nums` am `<html>`). Schriften liegen selbst gehostet unter `@fontsource`; `theme.ts` lädt `fonts.ts` per dynamischem Import, also nur für das aktive Theme. Geladen werden nur die nötigen Schnitte (400, 600, Kursiv der Erzählschrift).

| Theme | Erzählung | Display | UI | Begründung |
|---|---|---|---|---|
| `fantasy` | Literata | Cinzel | Source Sans 3 | Literata ist für langes Lesen am Bildschirm gebaut und wirkt buchhaft; Cinzel (römische Inschriften-Versalien) trägt das Fantasy-Gefühl, ist aber für Fließtext ungeeignet und darum nur Überschrift; Source Sans 3 ist neutral, gut lesbar klein und hat tabellarische Ziffern. |
| `cyberpunk` | IBM Plex Sans | Orbitron | JetBrains Mono | Lesbarkeit vor Atmosphäre: Erzähltext in einer technischen, aber proportionalen Grotesk statt Monospace; Orbitron gibt Überschriften die Display-Anmutung; die UI als Terminal in JetBrains Mono, dessen Ziffern ohnehin gleich breit sind. |
| `journal` | Lora | Caveat | Inter | Lora ist eine ruhige, zeitgenössische Buchschrift für Tagebucheinträge; Caveat ist Handschrift und darum nur für Überschriften erlaubt; Inter entspricht der Systemanmutung eines Smartphones und hat tabellarische Ziffern. |

- **Neues Theme anlegen** (Beispiel `noir`):
  1. Ordner `src/themes/noir/` anlegen, am einfachsten als Kopie eines bestehenden Themes.
  2. `tokens.css`: alle Pflicht-Tokens aus `src/design/tokens.ts` unter `[data-theme='noir']` setzen. Texturen (Datei oder CSS-Gradient) nur über `--texture-background`.
  3. `fonts.ts`: die `@fontsource`-Schnitte importieren (Paket per `npm install @fontsource/<name>`, Wahl hier in der Tabelle begründen).
  4. `theme.ts`: Manifest mit `id` (Kleinbuchstaben, Ziffern, Bindestrich), `names` für jede UI-Sprache, `effects` (Varianten aus `src/design/effects/effects.ts`), `loadFonts: () => import('./fonts')`, dazu `import './tokens.css'`.
  5. Eine Zeile in `src/themes/index.ts`: `export { default as noir } from './noir/theme'`.
  6. `npm test -- --run` und `npm run test:e2e`: Der generische Theme-Test prüft das neue Theme automatisch (Manifest, Pflicht-Tokens, Kontrast ≥ 4,5:1, axe, kein Überlauf bei 375/768/1280 px).
- **Theme entfernen:** Ordner `src/themes/<id>/` und die Zeile in `src/themes/index.ts` löschen. Gespeicherte Präferenzen oder Weltprofile mit dieser ID fallen still auf den App-Standard zurück. Ist es das Standard-Theme (`src/themes/default.ts`), gilt das erste registrierte, bis `DEFAULT_THEME_ID` angepasst ist.
- **Schnittstellen:** `ThemeProvider` (`src/design/theme/`) setzt `data-theme` und lädt die Schriften; `useTheme()` liefert das aktive Manifest und `setAppTheme(id)` (Präferenz `app-theme` in `localStorage`). Kampagnen-Überschreibung und Weltprofil kommen als Props `campaignOverride` und `worldTheme` (für Tests) oder zur Laufzeit über `setCampaign({campaignId, worldTheme})`, das die Kampagnenansicht beim Öffnen setzt und beim Verlassen mit `null` zurücknimmt; `campaignOverride`/`setCampaignOverride` aus `useTheme()` lesen und speichern die Präferenz `campaign-theme:<id>`. Eine Vorschau ohne Umschalten der Seite zeigt `ThemePreview` (`src/design/theme/`): eigener `data-theme`-Kasten, Schriften werden nachgeladen. Den App-Standard wählt `ThemeSwitcher` (`src/design/theme/`, genutzt in den Einstellungen und auf `/_design`). Effekte nutzen Komponenten über `TextReveal` (mit `animate={false}` für Text, der schon da war), `Highlight`, `DiceReveal` und `DiceRoll` (`src/design/effects/`), nie über Klassen mit Theme-Namen. `DiceRoll` wirft beim Live-Wurf eines Zuges einen echten W20 (Ikosaeder aus `effects/d20.ts`: 20 gleichseitige Flächen, Gegenseiten ergeben 21, perspektivisch projiziert und pro Fläche schattiert, SVG ohne 3D-Bibliothek) auf die Seite: Er fliegt vom Bildschirmrand herein, wird bei jedem Aufsetzen abgelenkt und kippt um eine neue Achse, springt jedes Mal kürzer und niedriger (Zielringe immer näher an der Mitte, nie außerhalb des Bildschirms), rollt kurz aus, schaukelt nach und bleibt mit dem schon feststehenden Wert aufrecht nach vorn liegen. Jeder Wurf sieht anders aus. Danach Glanzlicht, Ring und Funken in der Farbe des Ergebnisgrads (kritischer Erfolg: Strahlenkranz, kritischer Fehlschlag: Ruckeln, Fehlschläge nur fallende Glut) und darunter Glyphe und Text des Grads, wenn er bekannt ist. Oben steht während des ganzen Wurfs eine Tafel (`DicePlaque`) mit dem Namen der Probe (`label`), dem SG bzw. dem Gegnerwert und der Leiter der Erfolgsgrade (kleinste Summe je Grad, beim kritischen Erfolg mit Mindestwurf); nach der Landung leuchtet der erreichte Grad auf, und unter dem Würfel steht die Summe (`DiceSum`: W20, Fertigkeit, Attribut, Umstände = Gesamt). Alle Zahlen kommen unverändert aus dem `roll`-Ereignis, das Frontend rechnet nichts; der SG gilt gegen das Gesamt, nicht gegen den W20. Die ganze Seite dahinter wird mit `--surface-overlay` abgedunkelt und leicht weichgezeichnet, damit Würfel, Tafel und Ergebnis im Fokus stehen. Das Ergebnis bleibt stehen, bis der Spieler „Weiter“ (`dice.continue`) drückt oder Esc; es verschwindet nie von selbst, auch nicht, wenn der Zug inzwischen fertig ist (der Wurf hängt deshalb in `StoryLog`, nicht im Live-Eintrag). Der Knopf bekommt nach der Landung den Fokus und gibt ihn danach zurück. Alles andere ist dekorativ (`aria-hidden`, `pointer-events: none`, Portal an `body`), der Würfelkörper nutzt die Farben der Wurfkarte (`--accent-action`, Ziffern `--text-on-accent`), Licht und Schatten mischen physikalisch nach Weiß und Schwarz. Die Live-Wurfkarte steht sofort im DOM (Screenreader), wird aber erst sichtbar, wenn der Würfel liegt (`onLanded`), damit das Ergebnis nicht vorweggenommen wird. Bei `prefers-reduced-motion` gibt es weder Wurf noch Verzögerung.
- **Primitives** (`src/design/primitives/`, alle auf `/_design` gezeigt): Button (Varianten `primary`, `secondary`, `ghost`, `danger`; 44 px hoch; `buttonClass()` für Links im Button-Aussehen), Panel (`raised`, `sunken`, `reading`; die Überschrift beschriftet die Region), Dialog (Bestätigung über `actions` und `closeLabel`), Tabs, Tooltip, Popover, Badge, OutcomeBadge (Ergebnisgrad: Farbe + Glyphe + Text), Meter (`role="meter"`, sichtbarer und vorgelesener `valueText`), Toast (`ToastProvider`/`useToast`, `aria-live="polite"`), Skeleton, EmptyState, ErrorState, InlineFieldError. Dialog, Tabs, Tooltip und Popover basieren auf Radix-Primitives; DropdownMenu kommt, sobald ein Feature es braucht. Toast ist eigener Code (Live-Region plus Timer), Radix Toast ist nicht in der Architektur vorgesehen.
- **Bewegung:** Dauer und Easing kommen aus Tokens. Animationen nur mit Bedeutung (Würfelergebnis, Zugfortschritt, Übergänge). Bei `prefers-reduced-motion` gibt es keine Bewegung außer Opazität. Eine Animation darf nie Information verdecken oder Eingaben blockieren.
- **Erweiterung:** Ein neues Primitive entsteht erst, wenn ein Muster in zwei Features gebraucht wird. Es wird mit Zuständen und Tastaturverhalten auf `/_design` (nur Dev) gezeigt.

## 5. API-Kommunikation

- Alle Aufrufe laufen über `src/api/client.ts` (Fehler → `ApiError` mit `status`, `code`, `title`, `errors`, `requestId`). Kein direktes `fetch` in Komponenten.
- Der Serverzustand liegt in **TanStack Query**. Query-Keys gibt es pro Bereich in `queries/<bereich>.ts`. Nach Mutationen und nach `turn_completed` werden die betroffenen Keys gezielt invalidiert.
- Zugstreaming läuft über `src/api/sse.ts`. Der Stream ist **nicht** die Wahrheit: Nach Ende oder Abbruch wird der Endstand per GET geholt.
- Idempotenz: Jeder Zug bekommt eine `client_turn_id` (UUID). Ein Retry sendet dieselbe ID.

## 6. Zustandsverwaltung

- **Serverzustand:** nur in TanStack Query. Werte nicht zusätzlich in `useState` spiegeln.
- **UI-Zustand** (offene Dialoge, Tabs, Hover) liegt lokal in der Komponente oder per Context innerhalb eines Features.
- **Formulare:** kontrollierte Komponenten. Fehler kommen aus dem 422-Format des Backends und werden den Feldern zugeordnet.
- **Präferenzen** (Schriftgröße, Ton aus/an, Debug-Details, UI-Sprache, App-Standard-Theme, Theme-Überschreibung pro Kampagne) liegen in `localStorage` und sind nie spielrelevant. Ton und Debug-Details: `usePreference` (`src/design/preferences/`), Schlüssel `completion-sound` und `debug-details`, Wert `on`.
- **Spielleitermodus:** `useGameMaster(id)` (`api/queries/rules.ts`) blendet Spielleiter-Funktionen ein; ohne Modus sind sie unsichtbar, das Backend erzwingt zusätzlich 403. Ist er an, zeigt `CampaignLayout` ein Banner.
- **Verboten:** clientseitig Würfe, Werte, Ressourcen oder Zustandsübergänge berechnen; optimistische Updates auf Spielzustand. Optimistische Updates sind nur für reine UI-Präferenzen erlaubt.
- Keine Mock-Daten im Produktcode. MSW wird nur in Tests verwendet.

## 7. Fehler- und Ladezustände

- **Laden:** Skeletons in der Form des Inhalts. Spinner nur für Aktionen unter etwa 1 Sekunde.
- **Fehler:** `ErrorState` mit verständlichem Text je `code`, Retry, wenn sinnvoll, und sichtbarer `request_id`.
  - `ai_unavailable`: Hinweis, dass die KI nicht erreichbar ist; die Eingabe bleibt erhalten.
  - `pending_choice`: öffnet den offenen Dialog (`?choose=<art>`, `src/lib/choice.ts`; angezeigt von `ChoiceDialog` im `CampaignLayout`).
- **Leer:** `EmptyState` mit nächster sinnvoller Aktion.
- **Erfolg:** dezenter Toast nur bei Aktionen ohne sichtbare Folge.

## 8. Barrierefreiheit

- Alles ist per Tastatur erreichbar und bedienbar. Der Fokus ist sichtbar. Dialoge haben eine Fokusfalle und geben den Fokus zurück.
- Semantisches HTML zuerst, ARIA nur ergänzend. Laufende Erzählung in `aria-live="polite"` mit gedrosselten Updates.
- Textkontrast ≥ 4.5:1, große Schrift ≥ 3:1. Information nie nur über Farbe.
- Graphen und Karten (Cytoscape) brauchen eine gleichwertige Listen-Alternative. Umsetzung: der Graph (`design/game/Graph.tsx`) ist `aria-hidden`, die Liste daneben enthält jeden Knoten mit Zustand, Wegen und Aktionen.
- Drag-and-drop ist immer optional, jede Aktion geht auch per Klick oder Tastatur.
- Prüfung: `@axe-core/playwright` auf jeder Route. `serious`/`critical` sind Fehler.

## 9. Responsive UI

- Mobile-first. Geprüfte Breiten sind 375, 768 und 1280 px.
- Mobil: Die Abenteuer-Ansicht zeigt die Eingabe ohne Scrollen und den letzten Absatz nach einem Tipp auf „Zum Ende“ (die Geschichte scrollt nicht von selbst mit, damit niemand beim Lesen verdrängt wird); Seitenpanels werden zu Tabs oder Sheets.
- Mindestgröße für Touch-Ziele: 44 × 44 px.

## 10. Frontend-Tests

| Werkzeug | Zweck |
|---|---|
| Vitest + Testing Library | Komponenten und Hooks, Interaktionen per `user-event`, alle Zustände (Laden, Fehler, leer, Erfolg) |
| MSW | API-Antworten in Komponententests, mit Typen aus `schema.d.ts` |
| Playwright | E2E gegen das **echte** Backend mit Fake-KI (`AI_FAKE_SCRIPT`); axe-Prüfung; Screenshots bei 3 Breiten. `npm run test:e2e` startet selbst `uv run python -m tests.e2e_server --write-script` (Port 8765, `APP_ENV=test`, frischer Datenordner im Temp-Verzeichnis) und Vite auf Port 5174; nötig sind `uv` mit `backend/`-Abhängigkeiten (`uv sync`) und einmalig `npx playwright install chromium`. Die Fake-KI (`CyclingFake`) antwortet je Zweck bzw. `Zweck:Schema` im Kreis (`Zweck#wörter` gewinnt, wenn die neueste Nutzernachricht die Wörter enthält – nur in ihrem `<playerAction>`- bzw. `<narration>`-Block, wenn sie einen hat; `{npc}` wird zur ID der ersten anwesenden Figur im Prompt), Tests dürfen also beliebig viele Spiele starten, Züge spielen und sich bewegen; ein Worker bleibt, weil die Antworten geteilt sind. Test-Helfer: `src/test/renderApp.tsx` (echte Routen und Provider, MSW-Server mit Standardantworten inkl. Szene, Verlauf und Kalender, Fixtures `scene()`, `historyEntry()`, `calendarView()`, `sheet()`, `thing()`, `settled()`; Standard: Spielleitermodus aus, Bilder ohne Provider), `src/test/FakeEventSource.ts` (SSE von Hand treiben), `e2e/helpers.ts` (`createCampaign`, `tabTo` mit `maxPresses`, axe, `expectFitsAt` für axe + Überlauf + Screenshot je Breite, beide auch mit `expect.soft`). Die Qualitätsprüfung steht in `e2e/quality.spec.ts`: jede Route in jedem Theme bei 375/768/1280 px, jede Route auf Deutsch ohne fehlenden Schlüssel, UI und Kampagne in verschiedenen Sprachen, Tastatur-Durchlauf mit sichtbarem Fokus, Messung eines Verlaufs mit 200 Einträgen. Neue Route → Zeile in `routes()` dort |

- Testtitel beschreiben das Verhalten (`"shows the roll card after a check"`); eine Funktions-ID in eckigen Klammern davor ist erlaubt.
- Befehle:
  - `npm test` – Unit und Komponenten;
  - `npm run test:e2e` – Playwright;
  - `npm run typecheck`;
  - `npm run lint`;
  - `npm run build` (danach `scripts/check-dist.mjs`: Secret-Muster und MSW im Bundle brechen ab);
  - `npm run lighthouse` (nach `npm run build`; startet Backend mit Fake-KI und `vite preview`, prüft Kampagnenliste und Abenteuer-Ansicht mit leerem Cache; scheitert bei LCP ≥ 2,5 s im Desktop-Profil, Mobil-Werte nur berichtet; Berichte in `test-results/lighthouse/`);
  - `npm run generate:api` / `npm run check:api` (Typen aus `backend/openapi.json`, ohne Diff).

## 11. Umgang mit Geheimnissen

- Das Frontend kennt **keine** Provider, Endpunkte mit Key oder API-Keys. Der KI-Status kommt ausschließlich von `GET /api/v1/ai/health`.
- `scripts/check-dist.mjs` (Teil von `npm run build`) durchsucht `dist/` nach Kanarienwerten und Mustern wie `OPENROUTER`, `sk-or-` oder `api_key`. Ein Treffer bricht den Build ab.
- Keine Secrets in `localStorage`, URLs, Query-Parametern oder Fehlermeldungen.
