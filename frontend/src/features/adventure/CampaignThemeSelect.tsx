import { useId } from 'react'
import { useTranslation } from 'react-i18next'
import { themes } from '../../design/theme/registry'
import { useTheme } from '../../design/theme/useTheme'

const FROM_WORLD = ''

/** NF-15: the player may override the world profile's theme for this campaign (a preference only). */
export function CampaignThemeSelect() {
  const { t } = useTranslation()
  const { campaignOverride, setCampaignOverride } = useTheme()
  const id = useId()
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-sm text-text-muted">
        {t('adventure.theme')}
      </label>
      <select
        id={id}
        value={campaignOverride ?? FROM_WORLD}
        onChange={(event) => setCampaignOverride(event.target.value || null)}
        className="min-h-11 rounded-md border border-border-strong bg-surface-raised px-3 text-text-primary"
      >
        <option value={FROM_WORLD}>{t('adventure.themeFromWorld')}</option>
        {themes.map((option) => (
          <option key={option.id} value={option.id}>
            {t(`themes:${option.id}`)}
          </option>
        ))}
      </select>
    </div>
  )
}
