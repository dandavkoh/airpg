import { useTranslation } from 'react-i18next'
import { useAnswerQuestOffer, useQuestOffers } from '../../api/queries/adventure'
import { Button } from '../../design/primitives/Button'
import { Dialog } from '../../design/primitives/Dialog'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Skeleton } from '../../design/primitives/Skeleton'

/** Machine part of the 409 detail (`quest_offer: …`, `ability_selection: …`). */
export type LockKind = 'quest_offer' | 'ability_selection'

export const lockKindOf = (detail: string | null): LockKind =>
  detail?.startsWith('ability_selection') ? 'ability_selection' : 'quest_offer'

interface LockDialogProps {
  campaignId: string
  kind: LockKind | null
  onClose: () => void
  language: string
}

/**
 * FP-020: an open choice blocks turns and moves (409 `pending_choice`). Quest offers are answered
 * here; the ability selection gets its own screen (basic in S20, complete in S37).
 */
export function LockDialog({ campaignId, kind, onClose, language }: LockDialogProps) {
  const { t } = useTranslation()
  return (
    <Dialog
      open={kind !== null}
      onOpenChange={(open) => !open && onClose()}
      title={t('adventure.lock.title')}
      description={kind && t(`adventure.lock.${kind}`)}
    >
      {kind === 'quest_offer' && <QuestOffers campaignId={campaignId} language={language} onDone={onClose} />}
    </Dialog>
  )
}

function QuestOffers({ campaignId, language, onDone }: { campaignId: string; language: string; onDone: () => void }) {
  const { t } = useTranslation()
  const offers = useQuestOffers(campaignId, true)
  const answer = useAnswerQuestOffer(campaignId)
  if (offers.isPending) return <Skeleton lines={2} />
  if (offers.isError) return <ErrorState error={offers.error} onRetry={() => void offers.refetch()} />
  if (offers.data.length === 0) return <p>{t('adventure.lock.noOffers')}</p>
  const reply = (questId: string, accept: boolean) =>
    answer.mutate(
      { questId, accept },
      {
        onSuccess: (left) => {
          if (left.length === 0) onDone()
        },
      },
    )
  return (
    <ul className="flex flex-col gap-4">
      {offers.data.map((quest) => (
        <li key={quest.id} className="rounded-md border border-border-subtle p-3">
          <h3 lang={language} className="font-semibold">
            {quest.name}
          </h3>
          {quest.description && (
            <p lang={language} className="text-sm">
              {quest.description}
            </p>
          )}
          <div className="mt-2 flex flex-wrap gap-2">
            <Button onClick={() => reply(quest.id, true)} aria-disabled={answer.isPending}>
              {t('adventure.lock.accept')}
            </Button>
            <Button variant="secondary" onClick={() => reply(quest.id, false)} aria-disabled={answer.isPending}>
              {t('adventure.lock.decline')}
            </Button>
          </div>
        </li>
      ))}
      {answer.isError && <ErrorState error={answer.error} />}
    </ul>
  )
}
