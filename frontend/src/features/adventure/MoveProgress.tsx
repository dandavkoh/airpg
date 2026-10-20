import { useTranslation } from 'react-i18next'
import type { ProgressEvent } from '../../api/sse'
import { Button } from '../../design/primitives/Button'

/** A move under way: the latest generation step for unexplored land (TI-14) and a way out. */
export function MoveProgress({ steps, onCancel }: { steps: readonly ProgressEvent[]; onCancel: () => void }) {
  const { t } = useTranslation()
  const step = steps.findLast((event) => event.step === 'location' || event.step === 'region')
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 font-ui">
      <p role="status" className="text-accent-ai">
        {step ? t(`adventure.moveProgress.${step.step}`, { name: step.name }) : t('adventure.moveProgress.travelling')}
      </p>
      <Button variant="ghost" onClick={onCancel}>
        {t('adventure.cancelMove')}
      </Button>
    </div>
  )
}
