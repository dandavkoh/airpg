import { useTranslation } from 'react-i18next'
import type { WorldProfile } from '../../api/queries/worldProfiles'
import { NumberField } from '../../design/forms/NumberField'

const AXES = ['idealism', 'grit', 'focus', 'seriousness'] as const

interface TonalScaleProps {
  profile: WorldProfile
  onChange: (patch: Partial<WorldProfile>) => void
  errors: Record<string, string>
}

/** Legacy `unifiedTonalScale`: one optional level per axis, for the prompts. */
export function TonalScale({ profile, onChange, errors }: TonalScaleProps) {
  const { t } = useTranslation()
  const scale = profile.tonal_scale ?? {}
  return (
    <fieldset className="mt-4 flex flex-col gap-3">
      <legend className="mb-2 font-ui text-lg font-semibold">{t('worldProfiles.tonal.title')}</legend>
      <p className="text-sm text-text-muted">{t('worldProfiles.tonal.hint')}</p>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
        {AXES.map((axis) => (
          <NumberField
            key={axis}
            nullable
            label={t(`worldProfiles.tonal.${axis}`)}
            hint={t(`worldProfiles.tonal.${axis}Hint`)}
            placeholder={t('worldProfiles.tonal.example')}
            value={scale[axis]}
            onChange={(level) => onChange({ tonal_scale: { ...scale, [axis]: level } })}
            error={errors[`tonal_scale.${axis}`]}
          />
        ))}
      </div>
    </fieldset>
  )
}
