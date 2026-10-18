import * as RadixDialog from '@radix-ui/react-dialog'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Button } from './Button'

interface DialogProps {
  /** Element that opens the dialog; receives focus back on close. */
  trigger: ReactNode
  title: ReactNode
  description?: ReactNode
  children?: ReactNode
  open?: boolean
  onOpenChange?: (open: boolean) => void
}

/** Modal dialog on Radix: focus trap, Escape, focus return (frontend/AGENTS.md §8). */
export function Dialog({ trigger, title, description, children, open, onOpenChange }: DialogProps) {
  const { t } = useTranslation()
  return (
    <RadixDialog.Root open={open} onOpenChange={onOpenChange}>
      <RadixDialog.Trigger asChild>{trigger}</RadixDialog.Trigger>
      <RadixDialog.Portal>
        <RadixDialog.Overlay className="fixed inset-0 bg-surface-overlay" />
        <RadixDialog.Content
          // without a description Radix needs an explicit "none" to not point at a missing element
          {...(description ? {} : { 'aria-describedby': undefined })}
          className="fixed inset-x-4 top-1/2 mx-auto max-h-dvh max-w-lg -translate-y-1/2 overflow-y-auto rounded-lg border border-border-strong bg-surface-raised p-6 text-text-primary shadow-overlay"
        >
          <RadixDialog.Title className="mb-2 text-2xl">{title}</RadixDialog.Title>
          {description && <RadixDialog.Description className="mb-4 text-text-muted">{description}</RadixDialog.Description>}
          {children}
          <div className="mt-6 flex justify-end">
            <RadixDialog.Close asChild>
              <Button variant="secondary">{t('ui.close')}</Button>
            </RadixDialog.Close>
          </div>
        </RadixDialog.Content>
      </RadixDialog.Portal>
    </RadixDialog.Root>
  )
}
