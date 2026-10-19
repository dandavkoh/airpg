import { useTranslation } from 'react-i18next'
import { refusalCode } from '../../lib/numbers'
import { ErrorState } from './ErrorState'

interface RefusalErrorProps {
  error: Error
  /** Catalog prefix of the rule codes, e.g. `items.refused` → `items.refused.closed`. */
  prefix?: string
  name?: string
}

/** A refused action (422) says why by its rule code; unknown codes say "not possible", anything else is an ErrorState. */
export function RefusalError({ error, prefix = 'items.refused', name }: RefusalErrorProps) {
  const { t } = useTranslation()
  const code = refusalCode(error)
  if (!code) return <ErrorState error={error} />
  return (
    <p role="alert" className="font-semibold text-status-danger">
      {t(`${prefix}.${code}`, { name, defaultValue: t('errors.invalid_action') })}
    </p>
  )
}
