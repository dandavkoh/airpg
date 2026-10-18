import { useTranslation } from 'react-i18next'
import { ApiError } from '../../api/client'
import { Button } from './Button'

interface ErrorStateProps {
  error: unknown
  /** Offered only where retrying makes sense. */
  onRetry?: () => void
}

/** Says what happened (by API `code`), shows the request id and offers a retry (frontend/AGENTS.md §7). */
export function ErrorState({ error, onRetry }: ErrorStateProps) {
  const { t } = useTranslation()
  const apiError = error instanceof ApiError ? error : null
  const message = apiError ? t(`errors.${apiError.code}`, { defaultValue: apiError.title }) : t('errors.unexpected')
  return (
    <div role="alert" className="flex flex-col items-start gap-3 rounded-lg border border-status-danger bg-surface-raised p-5">
      <p className="flex items-center gap-2 font-semibold text-status-danger">
        <span aria-hidden="true">⚠</span>
        {message}
      </p>
      {apiError?.requestId && (
        <p className="font-ui text-sm text-text-muted">{t('errors.requestId', { id: apiError.requestId })}</p>
      )}
      {onRetry && (
        <Button variant="secondary" onClick={onRetry}>
          {t('ui.retry')}
        </Button>
      )}
    </div>
  )
}
