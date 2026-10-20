import { useTranslation } from 'react-i18next'
import type { WorldProfile } from '../../api/queries/worldProfiles'
import { Field } from '../../design/primitives/Field'
import { LinesField } from '../../design/forms/LinesField'
import { whole } from '../../lib/numbers'
import { NumberField } from '../../design/forms/NumberField'
import { maxLengthOf, type FieldSpec } from './sections'

interface ProfileFieldsProps {
  fields: readonly FieldSpec[]
  profile: WorldProfile
  onChange: (patch: Partial<WorldProfile>) => void
  /** Errors by profile key. */
  errors: Record<string, string>
}

/**
 * The plain fields of one section, rendered by kind; labels come from `worldProfiles.field.<key>`, what a
 * field does from `worldProfiles.help.<key>` and an example from `worldProfiles.example.<key>`.
 */
export function ProfileFields({ fields, profile, onChange, errors }: ProfileFieldsProps) {
  const { t, i18n } = useTranslation()
  // not every field has a help text or an example
  const optional = (key: string) => (i18n.exists(key) ? t(key) : undefined)
  return (
    <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
      {fields.map(({ key, kind }) => {
        const label = t(`worldProfiles.field.${key}`)
        const maxLength = maxLengthOf({ key, kind })
        const help = optional(`worldProfiles.help.${key}`)
        const hint = [help, maxLength && t('worldProfiles.maxChars', { max: whole(maxLength, i18n.language) })].filter(Boolean).join(' ') || undefined
        const placeholder = optional(`worldProfiles.example.${key}`)
        const error = errors[key]
        const value: unknown = profile[key]
        // long texts and lists span both columns
        const wide = kind === 'long' || kind === 'lines' ? 'md:col-span-2' : ''
        const lang = key === 'language' ? undefined : profile.language
        let input
        if (kind === 'number') {
          input = <NumberField label={label} value={typeof value === 'number' ? value : 0} onChange={(n) => onChange({ [key]: n ?? 0 })} error={error} hint={hint} placeholder={placeholder} />
        } else if (kind === 'lines') {
          input = <LinesField label={label} value={Array.isArray(value) ? (value as string[]) : []} onChange={(lines) => onChange({ [key]: lines })} error={error} lang={lang} hint={hint} placeholder={placeholder} />
        } else {
          input = (
            <Field
              label={label}
              value={typeof value === 'string' ? value : ''}
              // an empty optional id means "not set"
              onChange={(text) => onChange({ [key]: kind === 'optionalId' && text === '' ? null : text })}
              error={error}
              hint={hint}
              placeholder={placeholder}
              maxLength={maxLength}
              multiline={kind === 'long'}
              lang={kind === 'optionalId' ? undefined : lang}
            />
          )
        }
        return (
          <div key={key} className={wide}>
            {input}
          </div>
        )
      })}
    </div>
  )
}
