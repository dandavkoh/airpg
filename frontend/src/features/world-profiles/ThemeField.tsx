import { useTranslation } from 'react-i18next'
import { themes } from '../../design/theme/registry'
import { ThemePreview } from '../../design/theme/ThemePreview'
import { SelectField } from '../../design/forms/SelectField'

interface ThemeFieldProps {
  /** `ui_theme` of the profile; empty means the app default. */
  value: string
  onChange: (themeId: string) => void
  error?: string
}

/** The display theme of campaigns from this profile (NF-15), with a live preview. */
export function ThemeField({ value, onChange, error }: ThemeFieldProps) {
  const { t } = useTranslation()
  return (
    <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
      <SelectField
        label={t('ui.theme')}
        value={value}
        onChange={onChange}
        error={error}
        options={[
          { value: '', label: t('newGame.save.appTheme') },
          ...themes.map((theme) => ({ value: theme.id, label: t(`themes:${theme.id}`) })),
        ]}
      />
      <ThemePreview themeId={value} />
    </div>
  )
}
