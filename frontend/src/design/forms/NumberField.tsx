import { useState } from 'react'
import { Field } from '../primitives/Field'

interface NumberFieldProps {
  label: string
  value: number | null | undefined
  /** `null` only when `nullable`: an empty field means "not set". */
  onChange: (value: number | null) => void
  error?: string
  hint?: string
  placeholder?: string
  nullable?: boolean
}

/**
 * A number typed as text: while focused the raw text stays (an emptied field does not jump to 0); a valid
 * number is passed on at once. The backend checks ranges (422).
 */
export function NumberField({ label, value, onChange, error, hint, placeholder, nullable = false }: NumberFieldProps) {
  const [draft, setDraft] = useState<string | null>(null)
  const change = (text: string) => {
    setDraft(text)
    if (text.trim() === '') {
      if (nullable) onChange(null)
      return
    }
    const number = Number(text)
    if (Number.isFinite(number)) onChange(number)
  }
  return (
    <div onBlur={() => setDraft(null)}>
      <Field label={label} type="number" value={draft ?? (value == null ? '' : String(value))} onChange={change} error={error} hint={hint} placeholder={placeholder} />
    </div>
  )
}
