import { useId, useState, type KeyboardEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Button } from '../../design/primitives/Button'
import { Popover } from '../../design/primitives/Popover'

/** Player prefixes of the backend's `parse_action` (FP-006, FP-009); the rest need game-master mode. */
const PREFIXES = ['#', '?'] as const
const GM_PREFIXES = ['!', '!!', '@', '@@', '@@@', '<N>', '<f>'] as const

interface ActionInputProps {
  onSubmit: (text: string) => void
  /** While a turn runs, nothing is sent; the field stays focusable. */
  busy: boolean
  /** Text of a turn that did not go through; it comes back into the field. */
  kept: string | null
}

/** Free-text action (FP-001): Enter sends, Shift+Enter breaks the line, with a prefix help. */
export function ActionInput({ onSubmit, busy, kept }: ActionInputProps) {
  const { t } = useTranslation()
  const id = useId()
  const [text, setText] = useState(kept ?? '')
  const [shownKept, setShownKept] = useState(kept)
  if (kept !== shownKept) {
    // a turn that did not go through brings its text back (adjusting state while rendering)
    setShownKept(kept)
    if (kept !== null) setText(kept)
  }

  const send = () => {
    const value = text.trim()
    if (busy || !value) return
    setText('')
    onSubmit(value)
  }
  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      send()
    }
  }

  return (
    <form
      className="flex flex-col gap-2"
      onSubmit={(event) => {
        event.preventDefault()
        send()
      }}
    >
      <label htmlFor={id} className="sr-only">
        {t('adventure.input.label')}
      </label>
      <textarea
        id={id}
        rows={2}
        value={text}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={onKeyDown}
        placeholder={t('adventure.input.placeholder')}
        className="w-full resize-y rounded-md border border-border-strong bg-surface-raised p-3 font-narrative text-text-primary"
      />
      <div className="flex items-center justify-between gap-2">
        <Popover
          label={t('adventure.prefixes.title')}
          trigger={<Button variant="ghost">{t('adventure.prefixes.open')}</Button>}
        >
          <h2 className="mb-2 font-ui font-semibold">{t('adventure.prefixes.title')}</h2>
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 font-ui text-sm">
            {PREFIXES.map((prefix) => (
              <PrefixRow key={prefix} prefix={prefix} text={t(`adventure.prefixes.${prefix}`)} />
            ))}
          </dl>
          <p className="mt-3 mb-1 font-ui text-sm text-text-muted">{t('adventure.prefixes.gm')}</p>
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 font-ui text-sm">
            {GM_PREFIXES.map((prefix) => (
              <PrefixRow key={prefix} prefix={prefix} text={t(`adventure.prefixes.${prefix}`)} />
            ))}
          </dl>
        </Popover>
        <Button type="submit" aria-disabled={busy || !text.trim()}>
          {t('adventure.input.send')}
        </Button>
      </div>
    </form>
  )
}

function PrefixRow({ prefix, text }: { prefix: string; text: string }) {
  return (
    <>
      <dt>
        <code>{prefix}</code>
      </dt>
      <dd>{text}</dd>
    </>
  )
}
