import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { useAiHealth } from '../api/queries/system'

/** Shown while the AI cannot play (architecture §13): campaigns still load and can be managed. */
export function AiStatusBanner() {
  const { t } = useTranslation()
  const ai = useAiHealth()
  // an unreachable backend is reported by the screens themselves; diagnostics has the details
  if (!ai.isSuccess || ai.data.status === 'configured') return null
  return (
    <div role="status" className="border-b border-status-warning bg-surface-raised">
      <p className="mx-auto flex max-w-5xl flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2 text-text-primary">
        <span aria-hidden="true" className="text-status-warning">
          ⚠
        </span>
        <span>{t(`aiBanner.${ai.data.status}`)}</span>
        <Link to="/diagnostics" className="font-ui text-accent-action underline underline-offset-4">
          {t('aiBanner.details')}
        </Link>
      </p>
    </div>
  )
}
