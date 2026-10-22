import { useTranslation } from 'react-i18next'
import type { RolledCheck } from './DicePlaque'

/**
 * How the total came about, under the landed die: the d20, each modifier with its sign, and the total — all as
 * the backend sent them; nothing is added up here. Left out when the event has no parts.
 */
export function DiceSum({ die, check }: { die: number; check: RolledCheck }) {
  const { t, i18n } = useTranslation()
  const { skill, attribute_bonus: attribute, circumstance, total } = check
  if (skill === undefined || attribute === undefined || circumstance === undefined || total === undefined) return null
  const signed = new Intl.NumberFormat(i18n.language, { signDisplay: 'always' })
  const parts = [
    t('dice.die', { die }),
    t('dice.skill', { value: signed.format(skill) }),
    t('dice.attribute', { value: signed.format(attribute) }),
    t('dice.circumstance', { value: signed.format(circumstance) }),
  ]
  return (
    <p className="dice-roll-sum flex flex-wrap items-baseline justify-center gap-x-3 rounded-md bg-surface-raised px-3 py-1 font-ui text-sm text-text-primary shadow-overlay">
      {parts.map((part) => (
        <span key={part}>{part}</span>
      ))}
      <span className="font-display text-xl font-semibold">{t('dice.sum', { total })}</span>
    </p>
  )
}
