import { useTranslation } from 'react-i18next'
import { useRouteError } from 'react-router'
import { ApiError } from '../api/client'

/** Route error element: render errors and failed loaders land here instead of a white page. */
export function ErrorPage() {
  const { t } = useTranslation()
  const error = useRouteError()
  console.error(error)
  const apiError = error instanceof ApiError ? error : null
  return (
    <div role="alert">
      <p>{apiError ? t(`errors.${apiError.code}`, { defaultValue: apiError.title }) : t('errors.unexpected')}</p>
      {apiError?.requestId && <p>{t('errors.requestId', { id: apiError.requestId })}</p>}
      <button type="button" onClick={() => window.location.reload()}>
        {t('errors.reload')}
      </button>
    </div>
  )
}
