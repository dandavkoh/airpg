/** A BCP-47 code's name in the UI language, or null for a code `Intl` rejects (the backend has the last word). */
export function languageName(code: string, uiLanguage: string): string | null {
  try {
    return new Intl.DisplayNames([uiLanguage], { type: 'language' }).of(code) ?? null
  } catch {
    return null
  }
}
