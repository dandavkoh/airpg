import * as RadixTooltip from '@radix-ui/react-tooltip'
import type { ReactElement, ReactNode } from 'react'

const OPEN_DELAY_MS = 300

interface TooltipProps {
  content: ReactNode
  /** A focusable element; the tooltip opens on hover and on keyboard focus. */
  children: ReactElement
}

/** Supplementary hint only: never the sole carrier of information. */
export function Tooltip({ content, children }: TooltipProps) {
  return (
    <RadixTooltip.Provider delayDuration={OPEN_DELAY_MS}>
      <RadixTooltip.Root>
        <RadixTooltip.Trigger asChild>{children}</RadixTooltip.Trigger>
        <RadixTooltip.Portal>
          <RadixTooltip.Content
            sideOffset={6}
            className="max-w-xs rounded-sm border border-border-strong bg-surface-sunken px-3 py-2 text-sm text-text-primary shadow-overlay"
          >
            {content}
          </RadixTooltip.Content>
        </RadixTooltip.Portal>
      </RadixTooltip.Root>
    </RadixTooltip.Provider>
  )
}
