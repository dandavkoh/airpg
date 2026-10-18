import { useTranslation } from 'react-i18next'
import type { TurnRecord } from '../../api/sse'
import { DiceReveal } from '../../design/effects/DiceReveal'
import { OutcomeBadge, type Degree } from '../../design/primitives/OutcomeBadge'
import type { RollEvent } from './useTurn'

/** A check as the backend reported it; every number is shown unchanged (no client-side maths). */
export interface RollView {
  check: string | null
  die: number
  total: number
  dc: number | null
  degree: Degree | null
  /** Only in the final turn record. */
  parts?: { skill: number; attribute: number; circumstance: number }
}

export const rollOfEvent = (roll: RollEvent): RollView => ({
  check: roll.check,
  die: roll.die,
  total: roll.total,
  dc: roll.dc,
  degree: roll.outcome ?? null,
})

export function rollOfTurn(turn: TurnRecord): RollView | null {
  if (!turn.roll) return null
  const { result } = turn.roll
  return {
    check: turn.roll.skill ?? turn.roll.attribute,
    die: result.die,
    total: result.total,
    dc: result.dc,
    degree: result.degree,
    parts: { skill: result.skill, attribute: result.attribute_bonus, circumstance: result.circumstance },
  }
}

/** FP-003 display: die (with the theme's dice effect), total, DC, and the grade as colour, glyph and text. */
export function RollCard({ roll }: { roll: RollView }) {
  const { t } = useTranslation()
  return (
    <section
      aria-label={t('adventure.roll.label', { check: roll.check ?? t('adventure.roll.unnamed') })}
      className="flex flex-wrap items-center gap-4 rounded-lg border border-border-strong bg-surface-raised p-4 font-ui text-text-primary shadow-raised"
    >
      <div className="flex flex-col items-center">
        <span className="text-xs text-text-muted">{t('adventure.roll.die')}</span>
        <DiceReveal className="font-display text-4xl text-accent-action">
          <span data-testid="roll-die">{roll.die}</span>
        </DiceReveal>
      </div>
      <dl className="grid grid-cols-[auto_auto] gap-x-3 gap-y-1 text-sm">
        <dt className="text-text-muted">{t('adventure.roll.check')}</dt>
        <dd>{roll.check ?? t('adventure.roll.unnamed')}</dd>
        {roll.parts && (
          <>
            <dt className="text-text-muted">{t('adventure.roll.modifiers')}</dt>
            <dd>{t('adventure.roll.parts', roll.parts)}</dd>
          </>
        )}
        <dt className="text-text-muted">{t('adventure.roll.total')}</dt>
        <dd data-testid="roll-total" className="font-semibold">
          {roll.total}
        </dd>
        <dt className="text-text-muted">{t('adventure.roll.dc')}</dt>
        <dd data-testid="roll-dc">{roll.dc ?? t('adventure.roll.noDc')}</dd>
      </dl>
      {roll.degree && <OutcomeBadge degree={roll.degree} />}
    </section>
  )
}
