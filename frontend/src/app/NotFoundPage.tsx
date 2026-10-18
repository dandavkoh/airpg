import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { buttonClass } from '../design/primitives/Button'

export function NotFoundPage() {
  const { t } = useTranslation()
  return (
    <div className="mx-auto flex max-w-5xl flex-col items-start gap-4">
      <h1 className="text-3xl">{t('notFound.title')}</h1>
      <Link to="/" className={buttonClass('secondary')}>
        {t('notFound.back')}
      </Link>
    </div>
  )
}
