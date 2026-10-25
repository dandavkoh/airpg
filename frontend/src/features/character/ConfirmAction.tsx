import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Button } from '../../design/primitives/Button'
import { Dialog } from '../../design/primitives/Dialog'
import { RefusalError } from '../../design/primitives/RefusalError'

/** The part of a TanStack mutation without variables that the dialog drives. */
interface Action {
  mutate: (variables: undefined, options: { onSuccess: () => void }) => void
  reset: () => void
  isPending: boolean
  error: Error | null
}

interface ConfirmActionProps {
  label: string
  /** Accessible name of the trigger when the visible label alone is ambiguous; it contains the label. */
  ariaLabel?: string
  title: string
  description: ReactNode
  confirmLabel: string
  action: Action
}

/** A danger action on the sheet (reset, remove) that asks first; a refusal stays in the dialog. */
export function ConfirmAction({ label, ariaLabel, title, description, confirmLabel, action }: ConfirmActionProps) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        action.reset()
        setOpen(next)
      }}
      trigger={
        <Button variant="danger" aria-label={ariaLabel}>
          {label}
        </Button>
      }
      title={title}
      description={description}
      closeLabel={t('ui.cancel')}
      actions={
        <Button
          variant="danger"
          aria-disabled={action.isPending}
          onClick={() => !action.isPending && action.mutate(undefined, { onSuccess: () => setOpen(false) })}
        >
          {confirmLabel}
        </Button>
      }
    >
      {action.error && <RefusalError error={action.error} prefix="character.refused" />}
    </Dialog>
  )
}
