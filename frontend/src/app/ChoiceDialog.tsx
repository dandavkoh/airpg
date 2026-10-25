import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router'
import { Dialog } from '../design/primitives/Dialog'
import { AbilitySelection } from '../features/character/AbilitySelection'
import { SpellSwap } from '../features/character/SpellSwap'
import { QuestOffers } from '../features/quests/QuestOffers'
import { asChoice, CHOICE_PARAM } from '../lib/choice'

interface ChoiceDialogProps {
  campaignId: string
  /** Narration language of the campaign, for `lang` on its texts. */
  language: string | undefined
}

/** FP-020: quest offers are answered, abilities chosen and waiting spells answered here, over whichever view opened it. */
export function ChoiceDialog({ campaignId, language }: ChoiceDialogProps) {
  const { t } = useTranslation()
  const [params, setParams] = useSearchParams()
  const choice = asChoice(params.get(CHOICE_PARAM))
  const close = () =>
    setParams(
      (current) => {
        const next = new URLSearchParams(current)
        next.delete(CHOICE_PARAM)
        return next
      },
      { replace: true },
    )
  return (
    <Dialog
      open={choice !== null}
      onOpenChange={(open) => !open && close()}
      title={t('choice.title')}
      description={choice && t(`choice.${choice}`)}
    >
      {choice === 'quest_offer' && <QuestOffers campaignId={campaignId} language={language} onDone={close} />}
      {choice === 'ability_selection' && (
        <AbilitySelection campaignId={campaignId} language={language} onDone={close} />
      )}
      {choice === 'spell_swap' && <SpellSwap campaignId={campaignId} language={language} onDone={close} />}
    </Dialog>
  )
}
