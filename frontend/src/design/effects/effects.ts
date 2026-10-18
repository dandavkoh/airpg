/**
 * Meaningful motion as a fixed set of variants (architecture §6.1). A theme picks one per kind in its
 * `theme.ts`; it never ships component code. The CSS lives in `effects.css` (`effect-<kind>-<variant>`).
 */
export const TEXT_EFFECTS = ['ink', 'typewriter', 'message'] as const
export const HIGHLIGHT_EFFECTS = ['glow-arcane', 'glow-neon', 'marker'] as const
export const DICE_EFFECTS = ['dice-ink', 'dice-digital', 'dice-phone'] as const

export type TextEffect = (typeof TEXT_EFFECTS)[number]
export type HighlightEffect = (typeof HIGHLIGHT_EFFECTS)[number]
export type DiceEffect = (typeof DICE_EFFECTS)[number]

export interface ThemeEffects {
  text: TextEffect
  highlight: HighlightEffect
  /** The die of a roll card (`effect-<variant>`). */
  dice: DiceEffect
}
