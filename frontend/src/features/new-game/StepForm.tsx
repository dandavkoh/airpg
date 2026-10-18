import { useEffect, useId, useRef, type FormEvent, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Button } from '../../design/primitives/Button'

interface StepFormProps {
  title: string
  onSubmit: () => void
  /** Absent on the first step. */
  onBack?: () => void
  submitLabel: string
  /** Disables the submit while a backend check runs. */
  busy?: boolean
  /** Moves the focus to the heading, so keyboard and screen reader users land on the new step. */
  focusHeading: boolean
  /** Extra buttons next to Back/Next, e.g. "Save as world profile". */
  extra?: ReactNode
  children: ReactNode
}

/** One step of the new-game form: heading, fields, Back and Next. Enter submits. */
export function StepForm({ title, onSubmit, onBack, submitLabel, busy = false, focusHeading, extra, children }: StepFormProps) {
  const { t } = useTranslation()
  const headingId = useId()
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    if (focusHeading) heading.current?.focus()
  }, [focusHeading])
  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (!busy) onSubmit()
  }
  return (
    <form aria-labelledby={headingId} onSubmit={submit} noValidate className="flex flex-col gap-6">
      <h2 id={headingId} ref={heading} tabIndex={-1} className="text-2xl">
        {title}
      </h2>
      {children}
      <div className="flex flex-wrap justify-between gap-3">
        {onBack ? (
          <Button variant="secondary" onClick={onBack}>
            {t('newGame.back')}
          </Button>
        ) : (
          <span />
        )}
        <div className="flex flex-wrap gap-3">
          {extra}
          <Button type="submit" aria-disabled={busy}>
            {submitLabel}
          </Button>
        </div>
      </div>
    </form>
  )
}
