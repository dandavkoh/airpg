import { useId } from 'react'
import { useTranslation } from 'react-i18next'
import { Button } from '../../design/primitives/Button'
import { InlineFieldError } from '../../design/primitives/InlineFieldError'

interface PointRowProps {
  label: string
  abbreviation?: string
  description: string
  value: number
  /** Bounds from the backend; the free points are checked there on every change. */
  min: number
  max: number
  busy: boolean
  error?: string
  onSet: (value: number) => void
}

// aria-disabled, not disabled: a button that disables itself mid-click would drop the keyboard focus
const STEP_BUTTON = 'w-11 px-0 aria-disabled:cursor-not-allowed aria-disabled:opacity-60'

/** One attribute or skill with − and +; the shown value is the backend's. */
export function PointRow({ label, abbreviation, description, value, min, max, busy, error, onSet }: PointRowProps) {
  const { t } = useTranslation()
  const id = useId()
  const canLower = !busy && value > min
  const canRaise = !busy && value < max
  return (
    <li className="flex flex-col gap-1 rounded-md border border-border-subtle bg-surface-raised px-3 py-2">
      <div className="flex items-center gap-3">
        <span id={id} className="min-w-0 flex-1">
          <span className="font-semibold">{label}</span>
          {abbreviation && <span className="ml-2 text-sm text-text-muted">{abbreviation}</span>}
          {description && <span className="block truncate text-sm text-text-muted">{description}</span>}
        </span>
        <Button
          variant="secondary"
          className={STEP_BUTTON}
          aria-label={t('newGame.points.lower', { name: label })}
          aria-describedby={error ? `${id}-error` : undefined}
          aria-disabled={!canLower}
          onClick={() => {
            if (canLower) onSet(value - 1)
          }}
        >
          <span aria-hidden="true">−</span>
        </Button>
        <span className="w-8 text-center text-lg font-semibold" aria-labelledby={id}>
          {value}
        </span>
        <Button
          variant="secondary"
          className={STEP_BUTTON}
          aria-label={t('newGame.points.raise', { name: label })}
          aria-describedby={error ? `${id}-error` : undefined}
          aria-disabled={!canRaise}
          onClick={() => {
            if (canRaise) onSet(value + 1)
          }}
        >
          <span aria-hidden="true">+</span>
        </Button>
      </div>
      <InlineFieldError id={`${id}-error`} messages={error ? [error] : []} />
    </li>
  )
}
