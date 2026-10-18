/**
 * Meaningful motion as a fixed set of variants (architecture §6.1). A theme picks one per kind in its
 * `theme.ts`; it never ships component code. The CSS lives in `effects.css` (`effect-<kind>-<variant>`).
 * Dice variants arrive with the roll card in F4.
 */
export const TEXT_EFFECTS = ['ink', 'typewriter', 'message'] as const
export const HIGHLIGHT_EFFECTS = ['glow-arcane', 'glow-neon', 'marker'] as const

export type TextEffect = (typeof TEXT_EFFECTS)[number]
export type HighlightEffect = (typeof HIGHLIGHT_EFFECTS)[number]

export interface ThemeEffects {
  text: TextEffect
  highlight: HighlightEffect
}
