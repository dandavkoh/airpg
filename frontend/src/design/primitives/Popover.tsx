import * as RadixPopover from '@radix-ui/react-popover'
import type { ReactElement, ReactNode } from 'react'

interface PopoverProps {
  trigger: ReactElement
  /** Accessible name of the popover content. */
  label: string
  children: ReactNode
  /** Controlled use, e.g. opened by a hotkey; leave out for a self-managed popover. */
  open?: boolean
  onOpenChange?: (open: boolean) => void
}

/** Non-modal panel anchored to its trigger; Escape and outside click close it. */
export function Popover({ trigger, label, children, open, onOpenChange }: PopoverProps) {
  return (
    <RadixPopover.Root open={open} onOpenChange={onOpenChange}>
      <RadixPopover.Trigger asChild>{trigger}</RadixPopover.Trigger>
      <RadixPopover.Portal>
        <RadixPopover.Content
          aria-label={label}
          sideOffset={8}
          className="w-72 rounded-md border border-border-strong bg-surface-raised p-4 text-text-primary shadow-overlay"
        >
          {children}
        </RadixPopover.Content>
      </RadixPopover.Portal>
    </RadixPopover.Root>
  )
}
