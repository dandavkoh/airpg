import type { ReactNode } from 'react'
import { useTheme } from '../theme/useTheme'

/** Emphasised words with the active theme's highlight effect; keeps the surrounding text colour. */
export function Highlight({ children }: { children?: ReactNode }) {
  const { theme } = useTheme()
  return <mark className={`effect-highlight-${theme.effects.highlight}`}>{children}</mark>
}
