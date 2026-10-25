import { useTranslation } from 'react-i18next'
import type { components } from '../../api/schema'
import { kilograms } from '../../lib/numbers'
import { Meter } from '../primitives/Meter'

type Load = components['schemas']['Load']

/** What the character carries against the carrying capacity; overloaded is decided by the backend. */
export function LoadMeter({ load }: { load: Load }) {
  const { t, i18n } = useTranslation()
  const ui = i18n.language
  const values = { carried: kilograms(load.carried, ui), capacity: kilograms(load.capacity, ui) }
  return (
    <Meter
      label={t('character.load.label')}
      value={load.carried}
      max={load.capacity}
      valueText={t(load.overloaded ? 'character.load.overloaded' : 'character.load.value', values)}
      tone={load.overloaded ? 'warning' : 'info'}
    />
  )
}
