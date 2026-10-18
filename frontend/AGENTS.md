# frontend/AGENTS.md – Regeln für das Frontend

> **Stand:** Gerüst aus F0 (S15, 2026-10-18), noch keine Bildschirme. Befehle: §10. Die Regeln gelten ab Phase F0 (siehe [Roadmap](../docs/roadmap/frontend.md)).
> Übergeordnete Regeln: [/AGENTS.md](../AGENTS.md). Architektur: [docs/architecture.md](../docs/architecture.md) §6 und §9.

## 1. React und TypeScript

- React 18 mit Funktionskomponenten und Hooks.
- TypeScript `strict`, `noUncheckedIndexedAccess`. Kein `any`; `unknown` plus Narrowing an Grenzen.
- Eine Komponente pro Datei, Dateiname = Komponentenname. Hooks heißen `useXyz`.
- API-Typen werden **nur** aus `src/api/schema.d.ts` bezogen (generiert). Fachliche Typen nicht von Hand duplizieren.

## 1a. Internationalisierung (Entscheidung F-04)

- Die Bibliotheken sind **i18next** und **react-i18next**. Kataloge liegen unter `src/i18n/locales/<lang>/<namespace>.json`, Englisch (`en`) ist Quelle und Fallback, Deutsch (`de`) kommt als zweite Sprache.
- **Keine fest eingebauten UI-Texte** in Komponenten, auch nicht in `aria-label`, `title`, `alt` oder Platzhaltern. Ein Lint-Check bzw. Test findet Zeichenketten-Literale in JSX.
- Fehlertexte werden über den `code` der API übersetzt (`errors.<code>`). Der `title` des Backends dient nur als Fallback.
- Datum, Zahl und relative Zeit werden nur über `Intl` formatiert, mit der aktiven UI-Sprache. Die Spielzeit wird aus `{day_index, minute}` und den Kalenderdaten der Welt formatiert, nie aus Strings der KI.
- Spieltexte aus der Kampagne (Erzählung, Namen) werden **nicht** übersetzt, sie sind bereits in der Kampagnensprache. Die UI setzt `lang="<kampagnensprache>"` auf Erzählcontainer für Screenreader und Silbentrennung.
- Für Plural, Geschlecht und Satzbau gilt die ICU-Pluralisierung von i18next. Sätze werden nicht aus Fragmenten zusammengesetzt.
- Ein Test prüft, dass alle `de`-Schlüssel auch in `en` existieren und umgekehrt. Fehlende Übersetzungen fallen auf Englisch zurück und werden in der Entwicklung gewarnt.

## 2. Vite und Tailwind CSS

- Vite mit Dev-Proxy `/api` → Backend. Keine Umgebungsvariable mit Backend-Secrets. `VITE_*` nur für öffentliche Werte, etwa die Build-Version.
- Tailwind nutzt das Preset aus `src/design/`. Farben, Abstände und Radien kommen **nur** aus Tokens. Keine Hex-Werte und keine willkürlichen Werte (`[13px]`) in Komponenten, außer mit begründetem Kommentar.
- Kein CSS-in-JS. Komponenten-spezifisches CSS nur in seltenen Fällen über `@layer components`.

## 3. Komponentenstruktur

```
src/app/        Router, Provider, AppShell, ErrorBoundary
src/api/        client.ts, sse.ts, schema.d.ts (generiert), queries/<bereich>.ts
src/design/     semantische Tokens, tailwind-preset, primitives/, effects/
src/themes/     ein Ordner pro Theme (tokens.css, Schriften, Texturen, theme.ts) + index.ts (Registry)
src/features/<bereich>/  Bildschirme + bereichsspezifische Komponenten + Hooks
src/i18n/       i18next-Setup, locales/en, locales/de
src/lib/        reine Hilfsfunktionen (ohne React)
```

- `features/*` dürfen `design`, `api` und `lib` nutzen, aber nicht untereinander importieren. Gemeinsames wandert nach `design` oder `lib`, sobald es **zweimal** gebraucht wird, nicht vorher.
- Jede Oberfläche hat eine definierte Verantwortlichkeit, eine Datenquelle (Query-Key) und die Zustände Laden, Fehler, leer und Erfolg.
- Keine Platzhalter-Bildschirme ohne echte Funktion.

## 4. Designsystem

- **Themes (Entscheidung F-05, Architektur §6.1):** Das Aussehen hängt am Setting. `data-theme="<id>"` am `<html>`-Element wählt das Theme, wie Dark/Light-Mode. Erste Themes: `fantasy`, `cyberpunk`, `journal` („Tagebuch“).
  - Komponenten nutzen **nur semantische Tokens** (Rollen wie `--surface-reading`, `--accent-action`, `--accent-ai`, `--font-narrative`), nie Farbwerte, nie Theme-Namen. Kein `if (theme === …)` in Features.
  - Ein Theme ist ein Ordner `src/themes/<id>/` (`tokens.css` mit allen Pflicht-Tokens, eigene Schriften und Texturen, `theme.ts` mit Manifest und gewählten Effekt-Varianten) plus eine Zeile in `src/themes/index.ts`. Entfernen: Ordner und Zeile löschen. Sonst ändert sich nichts.
  - Animationen mit Bedeutung (Erscheinen der Erzählung, Würfel, Hervorhebung) sind Varianten in `src/design/effects/`; ein Theme wählt Varianten, es bringt keinen eigenen Komponenten-Code mit.
  - Jedes registrierte Theme durchläuft automatisch denselben Test: alle Pflicht-Tokens, Kontrast ≥ 4,5:1, axe auf `/_design`.
  - Theme-Wahl: Überschreibung pro Kampagne (Präferenz) vor Weltprofil (`theme`, optional) vor App-Standard (Einstellungen, Standard `fantasy`). Unbekannte IDs fallen still auf den App-Standard zurück.
- **Charakter des Fantasy-Themes:** dunkle, warme Flächen (Nacht und Tinte), Pergament für Lesebereiche, Akzente in Glut und Gold für Aktionen, Arkan-Violett für KI-Status. Die anderen Themes legen ihren Charakter in F1 fest und tragen ihn hier ein. In jedem Theme haben Ergebnisgrade eigene semantische Farben **plus** Text oder Icon, nie nur Farbe.
- **Typografie:** je Theme drei Rollen: eine lesestarke Schrift für Erzähltext, eine Display-Schrift nur für Überschriften und eine UI-Schrift mit tabellarischen Ziffern für Werte. Schriften liegen selbst gehostet unter `@fontsource` und werden nur für das aktive Theme geladen. Die konkrete Auswahl pro Theme wird in F1 begründet und hier eingetragen.
- **Primitives:** Button, Panel, Dialog, Tabs, Tooltip/Popover, Badge, Meter, Toast, Skeleton, EmptyState, ErrorState, InlineFieldError. Dialog, Tabs, Tooltip, Popover und DropdownMenu basieren auf Radix-Primitives.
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
- **Präferenzen** (Schriftgröße, Ton aus/an, UI-Sprache, App-Standard-Theme, Theme-Überschreibung pro Kampagne) liegen in `localStorage` und sind nie spielrelevant.
- **Verboten:** clientseitig Würfe, Werte, Ressourcen oder Zustandsübergänge berechnen; optimistische Updates auf Spielzustand. Optimistische Updates sind nur für reine UI-Präferenzen erlaubt.
- Keine Mock-Daten im Produktcode. MSW wird nur in Tests verwendet.

## 7. Fehler- und Ladezustände

- **Laden:** Skeletons in der Form des Inhalts. Spinner nur für Aktionen unter etwa 1 Sekunde.
- **Fehler:** `ErrorState` mit verständlichem Text je `code`, Retry, wenn sinnvoll, und sichtbarer `request_id`.
  - `ai_unavailable`: Hinweis, dass die KI nicht erreichbar ist; die Eingabe bleibt erhalten.
  - `pending_choice`: öffnet den offenen Dialog.
- **Leer:** `EmptyState` mit nächster sinnvoller Aktion.
- **Erfolg:** dezenter Toast nur bei Aktionen ohne sichtbare Folge.

## 8. Barrierefreiheit

- Alles ist per Tastatur erreichbar und bedienbar. Der Fokus ist sichtbar. Dialoge haben eine Fokusfalle und geben den Fokus zurück.
- Semantisches HTML zuerst, ARIA nur ergänzend. Laufende Erzählung in `aria-live="polite"` mit gedrosselten Updates.
- Textkontrast ≥ 4.5:1, große Schrift ≥ 3:1. Information nie nur über Farbe.
- Graphen und Karten (Cytoscape) brauchen eine gleichwertige Listen-Alternative.
- Drag-and-drop ist immer optional, jede Aktion geht auch per Klick oder Tastatur.
- Prüfung: `@axe-core/playwright` auf jeder Route. `serious`/`critical` blockieren den Abschluss einer Phase.

## 9. Responsive UI

- Mobile-first. Geprüfte Breiten sind 375, 768 und 1280 px.
- Mobil: Die Abenteuer-Ansicht zeigt Eingabe und letzten Absatz ohne Scrollen; Seitenpanels werden zu Tabs oder Sheets.
- Mindestgröße für Touch-Ziele: 44 × 44 px.

## 10. Frontend-Tests

| Werkzeug | Zweck |
|---|---|
| Vitest + Testing Library | Komponenten und Hooks, Interaktionen per `user-event`, alle Zustände (Laden, Fehler, leer, Erfolg) |
| MSW | API-Antworten in Komponententests, mit Typen aus `schema.d.ts` |
| Playwright | E2E gegen das **echte** Backend mit Fake-KI (`AI_FAKE_SCRIPT`); axe-Prüfung; Screenshots bei 3 Breiten |

- Testtitel enthalten die Feature-ID: `"[FP-140] zeigt Wurfkarte nach Probe"`.
- Befehle:
  - `npm test` – Unit und Komponenten;
  - `npm run test:e2e` – Playwright;
  - `npm run typecheck`;
  - `npm run lint`;
  - `npm run build` (danach `scripts/check-dist.mjs`);
  - `npm run generate:api` / `npm run check:api` (Typen aus `backend/openapi.json`, ohne Diff).

## 11. Umgang mit Geheimnissen

- Das Frontend kennt **keine** Provider, Endpunkte mit Key oder API-Keys. Der KI-Status kommt ausschließlich von `GET /api/v1/ai/health`.
- Ein CI-Skript durchsucht `dist/` nach Kanarienwerten und Mustern wie `OPENROUTER`, `sk-or-` oder `api_key`. Ein Treffer bricht den Build ab.
- Keine Secrets in `localStorage`, URLs, Query-Parametern oder Fehlermeldungen.
