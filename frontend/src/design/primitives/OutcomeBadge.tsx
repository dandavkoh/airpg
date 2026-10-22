import { useTranslation } from 'react-i18next'
import type { components } from '../../api/schema'

export type Degree = components['schemas']['Degree']

export type Grade = 'critical-success' | 'success' | 'partial' | 'failure' | 'critical-failure'

/** Ten backend degrees on five outcome colours; each grade also has its own glyph and the text. */
const GRADE: Record<Degree, Grade> = {
  critical_success: 'critical-success',
  automatic_success: 'success',
  major_success: 'success',
  success: 'success',
  barely_succeeded: 'partial',
  barely_failed: 'partial',
  failure: 'failure',
  major_failure: 'failure',
  implausible_failure: 'failure',
  critical_failure: 'critical-failure',
}

const STYLE: Record<Grade, { className: string; glyph: string }> = {
  'critical-success': { className: 'border-outcome-critical-success text-outcome-critical-success', glyph: '✦' },
  success: { className: 'border-outcome-success text-outcome-success', glyph: '✓' },
  partial: { className: 'border-outcome-partial text-outcome-partial', glyph: '≈' },
  failure: { className: 'border-outcome-failure text-outcome-failure', glyph: '✗' },
  'critical-failure': { className: 'border-outcome-critical-failure text-outcome-critical-failure', glyph: '☠' },
}

/** Grade, colour classes (text and border) and glyph of a degree, for every display of an outcome. */
export function outcomeLook(degree: Degree) {
  const grade = GRADE[degree]
  return { grade, ...STYLE[grade] }
}

/** Result grade of a check: colour plus glyph plus translated text, never colour alone. */
export function OutcomeBadge({ degree }: { degree: Degree }) {
  const { t } = useTranslation()
  const { className, glyph } = outcomeLook(degree)
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-sm border-2 bg-surface-raised px-2 py-0.5 font-ui text-sm font-semibold ${className}`}
    >
      <span aria-hidden="true">{glyph}</span>
      {t(`outcome.${degree}`)}
    </span>
  )
}
