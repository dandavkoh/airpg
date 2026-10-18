import type { ReactNode } from 'react'

interface EmptyStateProps {
  title: ReactNode
  description?: ReactNode
  /** The next sensible step, usually a Button. */
  action?: ReactNode
}

export function EmptyState({ title, description, action }: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center gap-3 rounded-lg border border-dashed border-border-strong px-6 py-10 text-center">
      <p className="font-display text-xl text-text-primary">{title}</p>
      {description && <p className="max-w-prose text-text-muted">{description}</p>}
      {action}
    </div>
  )
}
