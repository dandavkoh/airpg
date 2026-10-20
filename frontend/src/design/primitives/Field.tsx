import { useId } from 'react'
import { InlineFieldError } from './InlineFieldError'

const INPUT =
  'min-h-11 w-full rounded-md border border-border-strong bg-surface-raised px-3 py-2 text-text-primary aria-invalid:border-status-danger'

interface FieldProps {
  label: string
  value: string
  onChange: (value: string) => void
  /** Translated message from the backend's 422 for this field. */
  error?: string
  hint?: string
  /** Suggestions (native `<datalist>`); free input stays possible. */
  suggestions?: readonly { value: string; label?: string }[]
  multiline?: boolean
  lang?: string
  /** Native input type; the value stays a string, the caller converts it. */
  type?: 'text' | 'number' | 'time'
  /** An example value, shown while the field is empty. */
  placeholder?: string
  /** The backend's length limit; the browser stops typing beyond it. */
  maxLength?: number
}

/** Labelled text input with hint and inline backend error, linked for screen readers. */
export function Field({ label, value, onChange, error, hint, suggestions, multiline = false, lang, type = 'text', placeholder, maxLength }: FieldProps) {
  const id = useId()
  const describedBy = [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(' ') || undefined
  const shared = {
    id,
    value,
    lang,
    placeholder,
    maxLength,
    'aria-invalid': error ? true : undefined,
    'aria-describedby': describedBy,
    className: INPUT,
  }
  return (
    <div className="flex flex-col gap-1 font-ui">
      <label htmlFor={id} className="font-semibold">
        {label}
      </label>
      {hint && (
        <p id={`${id}-hint`} className="text-sm text-text-muted">
          {hint}
        </p>
      )}
      {multiline ? (
        <textarea {...shared} rows={3} onChange={(event) => onChange(event.target.value)} />
      ) : (
        <input {...shared} type={type} list={suggestions && `${id}-list`} onChange={(event) => onChange(event.target.value)} />
      )}
      {suggestions && (
        <datalist id={`${id}-list`}>
          {suggestions.map((option) => (
            <option key={option.value} value={option.value} label={option.label} />
          ))}
        </datalist>
      )}
      <InlineFieldError id={`${id}-error`} messages={error ? [error] : []} />
    </div>
  )
}
