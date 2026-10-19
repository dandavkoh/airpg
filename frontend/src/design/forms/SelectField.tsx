import { useId } from 'react'
import { InlineFieldError } from '../primitives/InlineFieldError'

const SELECT =
  'min-h-11 w-full rounded-md border border-border-strong bg-surface-raised px-3 text-text-primary aria-invalid:border-status-danger'

interface SelectFieldProps {
  label: string
  value: string
  onChange: (value: string) => void
  options: readonly { value: string; label: string }[]
  error?: string
  lang?: string
}

/** Labelled native select with the backend's field error, linked for screen readers. */
export function SelectField({ label, value, onChange, options, error, lang }: SelectFieldProps) {
  const id = useId()
  return (
    <div className="flex flex-col gap-1 font-ui">
      <label htmlFor={id} className="font-semibold">
        {label}
      </label>
      <select
        id={id}
        value={value}
        lang={lang}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${id}-error` : undefined}
        onChange={(event) => onChange(event.target.value)}
        className={SELECT}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
      <InlineFieldError id={`${id}-error`} messages={error ? [error] : []} />
    </div>
  )
}
