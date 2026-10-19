import { useTranslation } from 'react-i18next'
import type { components } from '../../api/schema'

/** FP-182: the spell of a turn as the backend resolved it — cast with its mana cost, or not enough mana. */
export function SpellLine({ spell }: { spell: components['schemas']['SpellCast'] }) {
  const { t, i18n } = useTranslation()
  const cost = new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 1 }).format(spell.cost)
  return (
    <p className="font-ui text-sm">
      <span aria-hidden="true">✦ </span>
      {spell.cast ? t('adventure.spell.cast', { name: spell.name, cost }) : t('adventure.spell.failed', { name: spell.name, cost })}
    </p>
  )
}
