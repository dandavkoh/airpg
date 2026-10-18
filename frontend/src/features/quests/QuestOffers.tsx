import { useTranslation } from 'react-i18next'
import { useAnswerQuestOffer, useQuestOffers } from '../../api/queries/adventure'
import { Button } from '../../design/primitives/Button'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Skeleton } from '../../design/primitives/Skeleton'
import { QuestDetails } from './QuestDetails'

interface QuestOffersProps {
  campaignId: string
  language: string | undefined
  /** Called once no offer is left; omitted where the list stays on screen. */
  onDone?: () => void
}

/** FP-090: offered quests wait for the player's answer and block turns until then (FP-020). */
export function QuestOffers({ campaignId, language, onDone }: QuestOffersProps) {
  const { t } = useTranslation()
  const offers = useQuestOffers(campaignId, true)
  const answer = useAnswerQuestOffer(campaignId)
  if (offers.isPending) return <Skeleton lines={2} />
  if (offers.isError) return <ErrorState error={offers.error} onRetry={() => void offers.refetch()} />
  if (offers.data.length === 0) return <p>{t('choice.noOffers')}</p>
  const reply = (questId: string, accept: boolean) =>
    !answer.isPending &&
    answer.mutate(
      { questId, accept },
      {
        onSuccess: async () => {
          const left = await offers.refetch()
          if (left.data?.length === 0) onDone?.()
        },
      },
    )
  return (
    <ul className="flex flex-col gap-4">
      {offers.data.map((quest) => (
        <li key={quest.id} className="flex flex-col gap-2 rounded-md border border-border-subtle p-3">
          <h3 lang={language} className="font-semibold">
            {quest.name}
          </h3>
          <QuestDetails quest={quest} language={language} />
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => reply(quest.id, true)} aria-disabled={answer.isPending}>
              {t('choice.accept')}
            </Button>
            <Button variant="secondary" onClick={() => reply(quest.id, false)} aria-disabled={answer.isPending}>
              {t('choice.decline')}
            </Button>
          </div>
        </li>
      ))}
      {answer.isError && <ErrorState error={answer.error} />}
    </ul>
  )
}
