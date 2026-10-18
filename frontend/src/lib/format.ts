/** Real dates (not game time) in the UI language, via Intl only (frontend/AGENTS.md §1a). */
export const formatDateTime = (iso: string, language: string): string =>
  new Intl.DateTimeFormat(language, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(iso))
