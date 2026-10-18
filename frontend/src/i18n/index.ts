import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'
import deCommon from './locales/de/common.json'
import enCommon from './locales/en/common.json'

export const resources = {
  en: { common: enCommon },
  de: { common: deCommon },
} as const

export type Language = keyof typeof resources
export const LANGUAGE_STORAGE_KEY = 'ui-language'

const isLanguage = (value: string | null | undefined): value is Language =>
  value != null && Object.hasOwn(resources, value)

/** Stored preference, else the browser language (en, de), else English. */
export function detectLanguage(): Language {
  let stored: string | null = null
  try {
    stored = localStorage.getItem(LANGUAGE_STORAGE_KEY)
  } catch {
    // storage blocked: fall through to the browser language
  }
  if (isLanguage(stored)) return stored
  const browser = navigator.language.split('-')[0]
  return isLanguage(browser) ? browser : 'en'
}

export const languages = Object.keys(resources) as Language[]

/** Switches the UI language and keeps it as a preference (frontend/AGENTS.md §6). */
export function setLanguage(language: Language): Promise<unknown> {
  try {
    localStorage.setItem(LANGUAGE_STORAGE_KEY, language)
  } catch {
    // storage blocked: the choice lasts for this page only
  }
  return i18n.changeLanguage(language)
}

void i18n.use(initReactI18next).init({
  resources,
  lng: detectLanguage(),
  fallbackLng: 'en',
  defaultNS: 'common',
  interpolation: { escapeValue: false }, // React escapes
  saveMissing: import.meta.env.DEV,
  missingKeyHandler: (languages, namespace, key) =>
    console.warn(`i18n: missing "${namespace}:${key}" for ${languages.join(', ')}`),
})

i18n.on('languageChanged', (language) => {
  document.documentElement.lang = language
})
document.documentElement.lang = i18n.language

export default i18n
