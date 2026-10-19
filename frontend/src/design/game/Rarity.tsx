import { useTranslation } from 'react-i18next'

/** FP-080: the rarities of `defs/rarities.yaml`, lowest first; the backend stores the label. */
const STYLE = {
  junk: { text: 'text-rarity-junk', border: 'border-rarity-junk', glyph: '·' },
  common: { text: 'text-rarity-common', border: 'border-rarity-common', glyph: '○' },
  uncommon: { text: 'text-rarity-uncommon', border: 'border-rarity-uncommon', glyph: '◇' },
  rare: { text: 'text-rarity-rare', border: 'border-rarity-rare', glyph: '◆' },
  epic: { text: 'text-rarity-epic', border: 'border-rarity-epic', glyph: '✧' },
  legendary: { text: 'text-rarity-legendary', border: 'border-rarity-legendary', glyph: '✦' },
  artifact: { text: 'text-rarity-artifact', border: 'border-rarity-artifact', glyph: '❂' },
} as const

type RarityKey = keyof typeof STYLE

function rarityKey(rarity: string | null | undefined): RarityKey | null {
  const key = rarity?.trim().toLowerCase()
  return key && key in STYLE ? (key as RarityKey) : null
}

/** Text colour of an item name by rarity; empty for none or an unknown one. */
export function rarityText(rarity: string | null | undefined): string {
  const key = rarityKey(rarity)
  return key ? STYLE[key].text : ''
}

/** Rarity as glyph plus text in its colour, never colour alone; an unknown rarity shows its own name. */
export function RarityBadge({ rarity }: { rarity: string | null | undefined }) {
  const { t } = useTranslation()
  if (!rarity) return null
  const key = rarityKey(rarity)
  const style = key ? STYLE[key] : { text: 'text-text-muted', border: 'border-border-strong', glyph: '○' }
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-sm border bg-surface-raised px-1.5 font-ui text-xs font-semibold ${style.text} ${style.border}`}
    >
      <span aria-hidden="true">{style.glyph}</span>
      {key ? t(`items.rarity.${key}`) : rarity}
    </span>
  )
}

/** Signed attribute bonuses of an item, e.g. "Strength +3, Luck −1", by the given labels. */
export function bonusText(bonuses: Record<string, number> | undefined, labelOf: (id: string) => string): string {
  return Object.entries(bonuses ?? {})
    .filter(([, value]) => value !== 0)
    .map(([id, value]) => `${labelOf(id)} ${value > 0 ? '+' : '−'}${Math.abs(value)}`)
    .join(', ')
}
