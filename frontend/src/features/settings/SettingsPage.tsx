import { useId } from 'react'
import { useTranslation } from 'react-i18next'
import { ThemeSwitcher } from '../../design/theme/ThemeSwitcher'
import { languages, setLanguage, type Language } from '../../i18n'

/** UI preferences only (frontend/AGENTS.md §6): UI language (NF-12) and the app default theme (NF-15). */
export function SettingsPage() {
  const { t } = useTranslation()
  return (
    <>
      <h1 className="mb-6 text-3xl">{t('settings.title')}</h1>
      <div className="flex max-w-prose flex-col gap-8">
        <section className="flex flex-col gap-2">
          <LanguageSelect />
          <p className="text-text-muted">{t('settings.languageHint')}</p>
        </section>
        <section className="flex flex-col gap-2">
          <ThemeSwitcher />
          <p className="text-text-muted">{t('settings.themeHint')}</p>
        </section>
      </div>
    </>
  )
}

const isLanguage = (value: string): value is Language => (languages as string[]).includes(value)

function LanguageSelect() {
  const { t, i18n } = useTranslation()
  const id = useId()
  return (
    <div className="flex items-center gap-3 font-ui">
      <label htmlFor={id} className="text-text-muted">
        {t('settings.language')}
      </label>
      <select
        id={id}
        value={i18n.resolvedLanguage}
        onChange={(event) => {
          if (isLanguage(event.target.value)) void setLanguage(event.target.value)
        }}
        className="min-h-11 rounded-md border border-border-strong bg-surface-raised px-3 text-text-primary"
      >
        {languages.map((language) => (
          // each language names itself, so it can be found whatever the current UI language
          <option key={language} value={language} lang={language}>
            {new Intl.DisplayNames([language], { type: 'language' }).of(language)}
          </option>
        ))}
      </select>
    </div>
  )
}
