import { useTranslation } from 'react-i18next'
import { useReset, type ResetKind } from '../../api/queries/character'
import { ConfirmAction } from './ConfirmAction'

/** Resets attributes and skills, abilities or spells after a confirmation; the backend decides what follows (e.g. the ability choice). */
export function ResetButton({ campaignId, kind }: { campaignId: string; kind: ResetKind }) {
  const { t } = useTranslation()
  const reset = useReset(campaignId, kind)
  return (
    <div className="mt-3">
      <ConfirmAction
        label={t(`character.reset.${kind}.label`)}
        title={t(`character.reset.${kind}.title`)}
        description={t(`character.reset.${kind}.description`)}
        confirmLabel={t('character.reset.confirm')}
        action={reset}
      />
    </div>
  )
}
