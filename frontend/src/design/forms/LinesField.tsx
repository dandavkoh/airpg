import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Field } from '../primitives/Field'

interface LinesFieldProps {
  label: string
  value: readonly string[]
  onChange: (value: string[]) => void
  error?: string
  lang?: string
}

/** A list of short texts, one per line; empty lines are dropped, the typed text stays while focused. */
export function LinesField({ label, value, onChange, error, lang }: LinesFieldProps) {
  const { t } = useTranslation()
  const [draft, setDraft] = useState<string | null>(null)
  const change = (text: string) => {
    setDraft(text)
    onChange(
      text
        .split('\n')
        .map((line) => line.trim())
        .filter(Boolean),
    )
  }
  return (
    <div onBlur={() => setDraft(null)}>
      <Field
        label={label}
        multiline
        value={draft ?? value.join('\n')}
        onChange={change}
        error={error}
        hint={t('worldProfiles.onePerLine')}
        lang={lang}
      />
    </div>
  )
}
