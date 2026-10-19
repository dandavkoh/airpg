import { useId } from 'react'
import { useTranslation } from 'react-i18next'
import { NumberField } from '../../design/forms/NumberField'
import { Field } from '../../design/primitives/Field'

type Value = unknown

interface RuleFieldsProps {
  value: Record<string, Value>
  onChange: (value: Record<string, Value>) => void
  /** Translated 422 messages by dotted path. */
  errors: Record<string, string>
  path?: string
}

const DEGREES = ['critical_success', 'major_success', 'success', 'barely_succeeded', 'failure', 'major_failure', 'critical_failure']
const isObject = (value: Value): value is Record<string, Value> => typeof value === 'object' && value !== null && !Array.isArray(value)

/**
 * FP-151: `CampaignRules` rendered by the shape the backend sends — switches as checkboxes, numbers as
 * number fields, formulas and texts as text fields, groups as fieldsets. Nothing is checked here; the
 * backend validates the whole set (422 at the field).
 */
export function RuleFields({ value, onChange, errors, path = '' }: RuleFieldsProps) {
  const entries = Object.entries(value)
  // plain values first, then groups
  const ordered = [...entries.filter(([, v]) => !isObject(v) && !Array.isArray(v)), ...entries.filter(([, v]) => isObject(v) || Array.isArray(v))]
  return (
    <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
      {ordered.map(([key, item]) => (
        <RuleField key={key} name={key} value={item} path={path ? `${path}.${key}` : key} errors={errors} onChange={(next) => onChange({ ...value, [key]: next })} />
      ))}
    </div>
  )
}

interface RuleFieldProps {
  name: string
  value: Value
  path: string
  errors: Record<string, string>
  onChange: (value: Value) => void
}

function RuleField({ name, value, path, errors, onChange }: RuleFieldProps) {
  const { t } = useTranslation()
  const id = useId()
  const label = DEGREES.includes(name) ? t(`outcome.${name}`) : t(`rules.field.${name}`, { defaultValue: name })
  const error = errors[path]
  if (typeof value === 'boolean')
    return (
      <label className="flex min-h-11 items-center gap-2 font-ui">
        <input type="checkbox" className="size-5" checked={value} onChange={(event) => onChange(event.target.checked)} />
        {label}
        {error && <span className="text-sm text-status-danger">{error}</span>}
      </label>
    )
  if (typeof value === 'number') return <NumberField label={label} value={value} onChange={(n) => onChange(n ?? 0)} error={error} />
  if (typeof value === 'string') return <Field label={label} value={value} onChange={onChange} error={error} />
  if (Array.isArray(value))
    return (
      <fieldset aria-labelledby={id} className="flex flex-col gap-2 md:col-span-2">
        <legend id={id} className="font-ui font-semibold">
          {label}
        </legend>
        <div className="grid grid-cols-2 gap-3">
          {value.map((item, index) => (
            <NumberField
              key={index}
              label={t('rules.tuple', { n: index + 1 })}
              value={typeof item === 'number' ? item : 0}
              onChange={(n) => onChange(value.map((old, i) => (i === index ? (n ?? 0) : old)))}
              error={errors[`${path}.${index}`]}
            />
          ))}
        </div>
      </fieldset>
    )
  if (isObject(value))
    return (
      <fieldset aria-labelledby={id} className="flex flex-col gap-3 rounded-md border border-border-subtle p-3 md:col-span-2">
        <legend id={id} className="px-1 font-ui text-lg font-semibold">
          {label}
        </legend>
        <RuleFields value={value} onChange={onChange} errors={errors} path={path} />
      </fieldset>
    )
  return null
}
