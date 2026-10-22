import { useId, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import type { SceneView } from '../../api/queries/adventure'
import { useTranslation } from 'react-i18next'
import { Button } from '../../design/primitives/Button'
import { Popover } from '../../design/primitives/Popover'
import { completions, isSlash, usage } from '../../lib/slashCommands'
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
  /** FP-182: learned spells with their cost, to name in the action. */
  spells?: SceneView['spells']
  language?: string
  /** More tools next to the prefix help, e.g. action suggestions. */
  tools?: ReactNode
  /** FP-160: a text starting with `/` goes here instead of becoming a turn. */
  onCommand?: (text: string) => void
  /** Offers the game master commands in the completion (FP-162). */
  gameMaster?: boolean
}

/** Free-text action (FP-001): Enter sends, Shift+Enter breaks the line, with a prefix help. */
export function ActionInput({ onSubmit, busy, kept, abilities = [], spells = [], language = 'en', tools, onCommand, gameMaster = false }: ActionInputProps) {
  const box = useRef<HTMLTextAreaElement>(null)
  const { t } = useTranslation()
  const id = useId()
  const [text, setText] = useState(kept ?? '')
  // FP-160: completion of slash commands while the name is typed (listbox under the field)
  const [active, setActive] = useState(0)
  const [dismissed, setDismissed] = useState<string | null>(null)
  const offered = onCommand && dismissed !== text ? completions(text, gameMaster) : []
  const highlighted = offered[Math.min(active, offered.length - 1)]
  const complete = (name: string) => {
    setText(`/${name} `)
    setActive(0)
    requestAnimationFrame(() => box.current?.focus())
  }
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
    if (onCommand && isSlash(value)) onCommand(value)
    else onSubmit(value)
  }
  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (highlighted) {
      const step = { ArrowDown: 1, ArrowUp: -1 }[event.key]
      if (step) {
        event.preventDefault()
        setActive((offered.indexOf(highlighted) + step + offered.length) % offered.length)
        return
      }
      if (event.key === 'Escape') {
        setDismissed(text)
        return
      }
      // Tab or Enter take the highlighted command unless it is already typed in full
      if ((event.key === 'Tab' || event.key === 'Enter') && !event.shiftKey && text.trim() !== `/${highlighted.name}`) {
        event.preventDefault()
        complete(highlighted.name)
        return
      }
    }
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
        onChange={(event) => {
          setText(event.target.value)
          setActive(0)
        }}
        onKeyDown={onKeyDown}
        placeholder={t('adventure.input.placeholder')}
        aria-autocomplete={onCommand ? 'list' : undefined}
        aria-controls={offered.length > 0 ? `${id}-commands` : undefined}
        aria-activedescendant={highlighted ? `${id}-command-${highlighted.name}` : undefined}
        className="w-full resize-y rounded-md border border-border-strong bg-surface-raised p-3 font-narrative text-text-primary"
      />
      {offered.length > 0 && (
        <ul
          id={`${id}-commands`}
          role="listbox"
          aria-label={t('slash.completions')}
          className="flex max-h-48 flex-col overflow-y-auto rounded-md border border-border-strong bg-surface-raised font-ui text-sm"
        >
          {offered.map((command) => (
            <li
              key={command.name}
              id={`${id}-command-${command.name}`}
              role="option"
              aria-selected={command === highlighted}
              // mouse down keeps the focus in the field
              onMouseDown={(event) => {
                event.preventDefault()
                complete(command.name)
              }}
              className={`flex min-h-11 cursor-pointer flex-wrap items-center gap-x-3 px-3 ${command === highlighted ? 'bg-surface-sunken text-accent-action' : ''}`}
            >
              <code>{usage(command)}</code>
              <span className="text-text-muted">{t(`slash.describe.${command.name}`)}</span>
              {command.gm && <span className="text-status-warning">{t('gm.badge')}</span>}
            </li>
          ))}
        </ul>
      )}
      <div className="flex items-center justify-between gap-2">
        <div className="flex flex-wrap gap-1">
        <AbilitiesPanel abilities={abilities} spells={spells} language={language} onPick={insert} />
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
