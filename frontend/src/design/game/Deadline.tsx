import { useTranslation } from 'react-i18next'
import { durationText } from '../../lib/numbers'
import { Badge } from '../primitives/Badge'

/** FP-053: a countdown's time left as text (the backend counts it); once passed it says so. */
export function Deadline({ remaining }: { remaining: number }) {
  const { t, i18n } = useTranslation()
  return remaining > 0 ? (
    <Badge tone="warning" icon="⏳">
      {t('trackers.left', { duration: durationText(remaining, i18n.language) })}
    </Badge>
  ) : (
    <Badge tone="danger" icon="⌛">
      {t('trackers.over')}
    </Badge>
  )
}
