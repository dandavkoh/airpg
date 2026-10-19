import { useTranslation } from 'react-i18next'
import { Badge } from '../primitives/Badge'

/** Marks what only the game master mode shows (FP-162): glyph and text, never colour alone. */
export function GmBadge() {
  const { t } = useTranslation()
  return (
    <Badge tone="warning" icon="⚙">
      {t('gm.badge')}
    </Badge>
  )
}
