import type { ReactNode } from 'react'
import { useTheme } from '../theme/useTheme'

/**
 * The die of a roll with the active theme's dice effect (ink, digital, phone). The value is shown from
 * the first frame; the effect only draws attention to it and never stands in for it.
 */
export function DiceReveal({ children, className = '' }: { children: ReactNode; className?: string }) {
  const { theme } = useTheme()
  return <span className={`inline-block effect-${theme.effects.dice} ${className}`}>{children}</span>
}
