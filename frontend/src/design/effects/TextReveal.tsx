import type { ReactNode } from 'react'
import { useTheme } from '../theme/useTheme'

interface TextRevealProps {
  children: ReactNode
  /** Campaign language of the text (BCP-47), for screen readers and hyphenation. */
  lang?: string
  className?: string
  /** False for text that was already on screen (e.g. after a reload), so only new paragraphs move. */
  animate?: boolean
}

/** Narration paragraph that appears with the active theme's text effect (ink, typewriter, message). */
export function TextReveal({ children, lang, className = '', animate = true }: TextRevealProps) {
  const { theme } = useTheme()
  return (
    <p lang={lang} className={`${animate ? `effect-text-${theme.effects.text}` : ''} ${className}`}>
      {children}
    </p>
  )
}
