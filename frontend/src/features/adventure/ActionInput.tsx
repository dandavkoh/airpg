import { useId, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import type { SceneView } from '../../api/queries/adventure'
import { useTranslation } from 'react-i18next'
import { Button } from '../../design/primitives/Button'
import { Popover } from '../../design/primitives/Popover'
import { AbilitiesPanel } from './AbilitiesPanel'

/** Player prefixes of the backend's `parse_action` (FP-006, FP-009); the rest need game-master mode. */
const PREFIXES = ['#', '?'] as const
const GM_PREFIXES = ['!', '!!', '@', '@@', '@@@', '<N>', '<f>'] as const

interface ActionInputProps {
  onSubmit: (text: string) => void
  /** While a turn runs, nothing is sent; the field stays focusable. */
  busy: boolean
  /** Text of a turn that did not go through; it comes back into the field. */
  kept: string | null
  /** FP-034: known abilities to name in the action. */
  abilities?: SceneView['player']['abilities']
  language?: string
  /** More tools next to the prefix help, e.g. action suggestions. */
  tools?: ReactNode
}

/** Free-text action (FP-001): Enter sends, Shift+Enter breaks the line, with a prefix help. */
export function ActionInput({ onSubmit, busy, kept, abilities = [], language = 'en', tools }: ActionInputProps) {
  const box = useRef<HTMLTextAreaElement>(null)
  const { t } = useTranslation()
  const id = useId()
  const [text, setText] = useState(kept ?? '')
  const [shownKept, setShownKept] = useState(kept)
  if (kept !== shownKept) {
    // a turn that did not go through brings its text back (adjusting state while rendering)
    setShownKept(kept)
    if (kept !== null) setText(kept)
  }

  // like legacy `insertTextIntoChatInputAtCursor`: replaces the selection, the cursor goes after it
  const insert = (name: string) => {
    const node = box.current
    const piece = `[${name}]`
    const start = node?.selectionStart ?? text.length
    const end = node?.selectionEnd ?? text.length
    setText(text.slice(0, start) + piece + text.slice(end))
    requestAnimationFrame(() => {
      node?.focus()
      node?.setSelectionRange(start + piece.length, start + piece.length)
    })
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
        ref={box}
        id={id}
        rows={2}
        value={text}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={onKeyDown}
        placeholder={t('adventure.input.placeholder')}
        className="w-full resize-y rounded-md border border-border-strong bg-surface-raised p-3 font-narrative text-text-primary"
      />
      <div className="flex items-center justify-between gap-2">
        <div className="flex flex-wrap gap-1">
        <AbilitiesPanel abilities={abilities} language={language} onPick={insert} />
        {tools}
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
        </div>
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
