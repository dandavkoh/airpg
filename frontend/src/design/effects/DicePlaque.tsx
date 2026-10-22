import { useTranslation } from 'react-i18next'
import { outcomeLook, type Degree } from '../primitives/OutcomeBadge'

/** The least total for a success grade, as the backend worked it out from the rules. */
export interface GradeStep {
  degree: Degree
  total: number
  /** A critical success also needs at least this natural die. */
  die_at_least?: number | null
}

/** What a roll is for and what it has to reach, as the live `roll` event carries it. */
export interface RolledCheck {
  /** Skill or attribute id, and its display name in the world's language. */
  check?: string | null
  label?: string | null
  dc?: number | null
  /** An opposed roll's opponent total; absent when it must stay hidden (a search). */
  opponent_total?: number | null
  total?: number
  skill?: number
  attribute_bonus?: number
  circumstance?: number
  grades?: GradeStep[]
}

/**
 * The plaque above the thrown die: what is rolled for, what the total has to reach and, step by step, the
 * least total for each success grade. Once the die rests, the grade reached lights up. Every number is shown
 * as the backend sent it.
 */
export function DicePlaque({ check, landed, degree }: { check: RolledCheck; landed: boolean; degree?: Degree | null }) {
  const { t } = useTranslation()
  const target =
    check.dc != null
      ? t('dice.dc', { dc: check.dc })
      : check.opponent_total != null
        ? t('dice.beat', { total: check.opponent_total })
        : t('dice.opposed')
  return (
    <div className="dice-roll-plaque absolute top-4 left-1/2 flex w-max max-w-full flex-col items-center gap-2 rounded-lg border-2 border-border-strong bg-surface-raised px-5 py-2 text-center shadow-overlay">
      <span className="font-display text-lg text-text-muted">{check.label ?? check.check ?? t('dice.check')}</span>
      <span className="font-display text-3xl text-accent-action">{target}</span>
      {check.grades && check.grades.length > 0 && (
        <ol className="flex flex-wrap justify-center gap-2 font-ui">
          {check.grades.map((step) => {
            const look = outcomeLook(step.degree)
            const reached = landed && step.degree === degree
            return (
              <li
                key={step.degree}
                className={`flex flex-col items-center rounded-md border-2 px-2 py-0.5 ${reached ? `dice-roll-reached bg-surface-sunken ${look.className}` : 'border-border-subtle text-text-primary'}`}
              >
                <span className="text-lg font-semibold">
                  {look.glyph} {t('dice.atLeast', { total: step.total })}
                </span>
                <span className="text-xs">{t(`outcome.${step.degree}`)}</span>
                {step.die_at_least != null && (
                  <span className="text-xs">{t('dice.critDie', { die: step.die_at_least })}</span>
                )}
              </li>
            )
          })}
        </ol>
      )}
    </div>
  )
}
