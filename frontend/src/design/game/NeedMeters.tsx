import { useTranslation } from 'react-i18next'
import type { components } from '../../api/schema'
import { whole } from '../../lib/numbers'
import { Meter } from '../primitives/Meter'

type NeedLine = components['schemas']['NeedLine']

/** FP-039: one bar per need (food, stamina, rest, mana …) with the threshold reached as text. */
export function NeedMeters({ needs }: { needs: readonly NeedLine[] }) {
  const { t, i18n } = useTranslation()
  const ui = i18n.language
  return needs.map((need) => (
    <Meter
      key={need.id}
      label={need.name}
      value={need.value}
      min={need.min}
      max={need.max}
      valueText={
        need.state
          ? t('character.needState', { state: need.state.name, value: whole(need.value, ui), max: whole(need.max, ui) })
          : t('character.ofMax', { value: whole(need.value, ui), max: whole(need.max, ui) })
      }
      tone="info"
    />
  ))
}
