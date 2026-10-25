import { useTranslation } from 'react-i18next'
import { useRules } from '../../api/queries/rules'

interface LimitNoteProps {
  campaignId: string
  kind: 'abilities' | 'spells'
  count: number
}

/** The campaign's limit for the player's abilities or spells (`max_abilities`, `max_spells`; 0 = none) and what happens at it. */
export function LimitNote({ campaignId, kind, count }: LimitNoteProps) {
  const { t } = useTranslation()
  const rules = useRules(campaignId).data
  const limit = kind === 'abilities' ? rules?.max_abilities : rules?.max_spells
  if (!rules || !limit) return null
  const full = count >= limit
  return (
    <p className="mb-2 font-ui text-sm text-text-muted">
      {t(`character.limit.${kind}`, { count, limit })}
      {full && ` ${t(rules.forget_to_learn ? 'character.limit.swap' : 'character.limit.full')}`}
    </p>
  )
}
