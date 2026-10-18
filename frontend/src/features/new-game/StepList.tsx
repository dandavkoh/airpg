import { useTranslation } from 'react-i18next'
import { STEPS, type Step } from './draft'

/** Where the player is in the form; the current step is marked for screen readers too. */
export function StepList({ current }: { current: Step }) {
  const { t } = useTranslation()
  const index = STEPS.indexOf(current)
  return (
    <ol aria-label={t('newGame.stepsLabel')} className="flex flex-wrap gap-x-6 gap-y-2 font-ui text-sm">
      {STEPS.map((step, i) => (
        <li
          key={step}
          aria-current={step === current ? 'step' : undefined}
          className={step === current ? 'font-semibold text-accent-action' : 'text-text-muted'}
        >
          {t('newGame.stepNumber', { number: i + 1 })} {t(`newGame.steps.${step}`)}
          {i < index && <span className="sr-only">{t('newGame.stepDone')}</span>}
        </li>
      ))}
    </ol>
  )
}
