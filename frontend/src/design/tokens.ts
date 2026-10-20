/**
 * Mandatory semantic tokens (F-05, architecture §6.1). Every theme defines all of them in its
 * `tokens.css` under `[data-theme="<id>"]`; components only ever use these roles.
 * Colours are opaque hex values so contrast can be checked; only `--surface-overlay` may be translucent.
 */
export const REQUIRED_TOKENS = [
  // surfaces
  '--surface-base',
  '--surface-raised',
  '--surface-sunken',
  '--surface-reading',
  '--surface-overlay',
  '--border-subtle',
  '--border-strong',
  '--focus-ring',
  // text
  '--text-primary',
  '--text-muted',
  '--text-on-reading',
  '--text-on-accent',
  // accents
  '--accent-action',
  '--accent-action-hover',
  '--accent-highlight',
  '--accent-ai',
  // semantics
  '--status-success',
  '--status-danger',
  '--status-warning',
  '--status-info',
  // outcome grades (critical success … critical failure)
  '--outcome-critical-success',
  '--outcome-success',
  '--outcome-partial',
  '--outcome-failure',
  '--outcome-critical-failure',
  // item rarity (junk … artifact, FP-080)
  '--rarity-junk',
  '--rarity-common',
  '--rarity-uncommon',
  '--rarity-rare',
  '--rarity-epic',
  '--rarity-legendary',
  '--rarity-artifact',
  // type roles
  '--font-narrative',
  '--font-display',
  '--font-ui',
  // shape and depth
  '--radius-sm',
  '--radius-md',
  '--radius-lg',
  '--shadow-raised',
  '--shadow-overlay',
  // background texture (never behind running text)
  '--texture-background',
  // motion
  '--motion-fast',
  '--motion-base',
  '--motion-slow',
  '--ease-standard',
] as const

export type Token = (typeof REQUIRED_TOKENS)[number]

/** Every foreground/background pairing the components use for text. Each must reach 4.5:1. */
export const TEXT_PAIRS: readonly (readonly [foreground: Token, background: Token])[] = [
  ['--text-primary', '--surface-base'],
  ['--text-primary', '--surface-raised'],
  ['--text-primary', '--surface-sunken'],
  ['--text-muted', '--surface-base'],
  ['--text-muted', '--surface-raised'],
  ['--text-on-reading', '--surface-reading'],
  ['--text-on-accent', '--accent-action'],
  ['--text-on-accent', '--accent-action-hover'],
  ['--accent-action', '--surface-raised'], // the die of a roll card
  ['--accent-highlight', '--surface-raised'],
  ['--accent-ai', '--surface-base'],
  ['--accent-ai', '--surface-raised'],
  ['--status-success', '--surface-raised'],
  ['--status-danger', '--surface-raised'],
  ['--status-warning', '--surface-raised'],
  ['--status-info', '--surface-raised'],
  ['--outcome-critical-success', '--surface-raised'],
  ['--outcome-success', '--surface-raised'],
  ['--outcome-partial', '--surface-raised'],
  ['--outcome-failure', '--surface-raised'],
  ['--outcome-critical-failure', '--surface-raised'],
  ['--rarity-junk', '--surface-raised'],
  ['--rarity-junk', '--surface-sunken'],
  ['--rarity-common', '--surface-raised'],
  ['--rarity-common', '--surface-sunken'],
  ['--rarity-uncommon', '--surface-raised'],
  ['--rarity-uncommon', '--surface-sunken'],
  ['--rarity-rare', '--surface-raised'],
  ['--rarity-rare', '--surface-sunken'],
  ['--rarity-epic', '--surface-raised'],
  ['--rarity-epic', '--surface-sunken'],
  ['--rarity-legendary', '--surface-raised'],
  ['--rarity-legendary', '--surface-sunken'],
  ['--rarity-artifact', '--surface-raised'],
  ['--rarity-artifact', '--surface-sunken'],
]

export const MIN_TEXT_CONTRAST = 4.5
