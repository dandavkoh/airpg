import type { ReactNode } from 'react'
import { useTheme } from '../theme/useTheme'

interface TextRevealProps {
  children: ReactNode
  /** Campaign language of the text (BCP-47), for screen readers and hyphenation. */
  lang?: string
  className?: string
}

/** Narration paragraph that appears with the active theme's text effect (ink, typewriter, message). */
export function TextReveal({ children, lang, className = '' }: TextRevealProps) {
  const { theme } = useTheme()
  return (
    <p lang={lang} className={`effect-text-${theme.effects.text} ${className}`}>
      {children}
    </p>
  )
}
