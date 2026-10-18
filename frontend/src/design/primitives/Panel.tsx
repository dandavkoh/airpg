import { useId, type HTMLAttributes, type ReactNode } from 'react'

export type PanelVariant = 'raised' | 'sunken' | 'reading'

const VARIANTS: Record<PanelVariant, string> = {
  raised: 'border border-border-subtle bg-surface-raised text-text-primary shadow-raised',
  sunken: 'bg-surface-sunken text-text-primary',
  // reading surface: the narration's home, never textured (architecture §6.1)
  reading: 'bg-surface-reading text-text-on-reading font-narrative text-lg leading-relaxed shadow-raised',
}

interface PanelProps extends HTMLAttributes<HTMLElement> {
  variant?: PanelVariant
  /** Visible heading; also labels the region. */
  heading?: ReactNode
  as?: 'section' | 'article' | 'div'
}

export function Panel({ variant = 'raised', heading, as: Element = 'section', className = '', children, ...props }: PanelProps) {
  const headingId = useId()
  return (
    <Element
      aria-labelledby={heading ? headingId : undefined}
      className={`rounded-lg p-5 ${VARIANTS[variant]} ${className}`}
      {...props}
    >
      {heading && (
        <h2 id={headingId} className="mb-3 text-xl">
          {heading}
        </h2>
      )}
      {children}
    </Element>
  )
}
