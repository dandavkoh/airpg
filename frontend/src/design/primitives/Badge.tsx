import type { ReactNode } from 'react'

export type BadgeTone = 'neutral' | 'success' | 'danger' | 'warning' | 'info' | 'ai'

const TONES: Record<BadgeTone, string> = {
  neutral: 'border-border-strong text-text-muted',
  success: 'border-status-success text-status-success',
  danger: 'border-status-danger text-status-danger',
  warning: 'border-status-warning text-status-warning',
  info: 'border-status-info text-status-info',
  ai: 'border-accent-ai text-accent-ai',
}

interface BadgeProps {
  tone?: BadgeTone
  /** Decorative glyph shown before the text; hidden from screen readers. */
  icon?: ReactNode
  children: ReactNode
}

/** Short status label. Always carries text, so the tone colour is never the only signal. */
export function Badge({ tone = 'neutral', icon, children }: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-sm border bg-surface-raised px-2 py-0.5 font-ui text-sm font-semibold ${TONES[tone]}`}
    >
      {icon && <span aria-hidden="true">{icon}</span>}
      {children}
    </span>
  )
}
