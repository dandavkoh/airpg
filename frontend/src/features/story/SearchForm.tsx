import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Button } from '../../design/primitives/Button'

/** A search field whose text applies on submit (Enter or the button), not on every key. */
export function SearchForm({ label, onSearch }: { label: string; onSearch: (q: string) => void }) {
  const { t } = useTranslation()
  const id = useId()
  const [text, setText] = useState('')
  return (
    <form
      role="search"
      aria-label={label}
      className="flex flex-wrap items-end gap-2 font-ui"
      onSubmit={(event) => {
        event.preventDefault()
        onSearch(text.trim())
      }}
    >
      <div className="flex grow flex-col gap-1">
        <label htmlFor={id} className="font-semibold">
          {label}
        </label>
        <input
          id={id}
          type="search"
          value={text}
          onChange={(event) => setText(event.target.value)}
          className="min-h-11 w-full rounded-md border border-border-strong bg-surface-raised px-3 text-text-primary"
        />
      </div>
      <Button type="submit" variant="secondary">
        {t('story.search')}
      </Button>
    </form>
  )
}
