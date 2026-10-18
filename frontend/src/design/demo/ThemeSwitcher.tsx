import { useId } from 'react'
import { useTranslation } from 'react-i18next'
import { themes } from '../theme/registry'
import { useTheme } from '../theme/useTheme'

/** Lists every registered theme; choosing one sets the app default (no reload). */
export function ThemeSwitcher() {
  const { t } = useTranslation()
  const { theme, setAppTheme } = useTheme()
  const id = useId()
  return (
    <div className="flex items-center gap-3 font-ui">
      <label htmlFor={id} className="text-text-muted">
        {t('design.theme')}
      </label>
      <select
        id={id}
        value={theme.id}
        onChange={(event) => setAppTheme(event.target.value)}
        className="min-h-11 rounded-md border border-border-strong bg-surface-raised px-3 text-text-primary"
      >
        {themes.map((option) => (
          <option key={option.id} value={option.id}>
            {t(`themes:${option.id}`)}
          </option>
        ))}
      </select>
    </div>
  )
}
