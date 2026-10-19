import { useId, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'
import { useCompleteObjective, useQuestOffers, useQuests, useScene, type Quest } from '../../api/queries/adventure'
import { Badge } from '../../design/primitives/Badge'
import { buttonClass } from '../../design/primitives/Button'
import { EmptyState } from '../../design/primitives/EmptyState'
import { ErrorState } from '../../design/primitives/ErrorState'
import { RefusalError } from '../../design/primitives/RefusalError'
import { Skeleton } from '../../design/primitives/Skeleton'
import { QuestActions } from './QuestActions'
import { QuestDetails } from './QuestDetails'
import { QuestOffers } from './QuestOffers'
import { Deadline } from '../../design/game/Deadline'

/** Route `/campaigns/:campaignId/quests` (FP-143): open offers, then the quest log. */
export function QuestsPage() {
  const { campaignId = '' } = useParams()
  const { t } = useTranslation()
  const quests = useQuests(campaignId)
  const offers = useQuestOffers(campaignId, true)
  const language = useScene(campaignId).data?.language

  const heading = <h1 className="text-2xl">{t('quests.title')}</h1>
  if (quests.isError) {
    return (
      <>
        {heading}
        <ErrorState error={quests.error} onRetry={() => void quests.refetch()} />
      </>
    )
  }
  if (!quests.data || offers.isPending) {
    return (
      <>
        {heading}
        <Skeleton lines={4} />
      </>
    )
  }
  const open = quests.data.filter((quest) => !quest.completed)
  const done = quests.data.filter((quest) => quest.completed)
  const offered = (offers.data?.length ?? 0) > 0
  return (
    <div className="flex flex-col gap-6">
      {heading}
      {offered && (
        <Section title={t('quests.offers')}>
          <QuestOffers campaignId={campaignId} language={language} />
        </Section>
      )}
      {quests.data.length === 0 && !offered ? (
        <EmptyState
          title={t('quests.empty')}
          description={t('quests.emptyHint')}
          action={
            <Link to=".." relative="path" className={buttonClass('secondary')}>
              {t('quests.toAdventure')}
            </Link>
          }
        />
      ) : (
        <>
          <Section title={t('quests.open')}>
            <QuestList campaignId={campaignId} quests={open} language={language} empty={t('quests.noneOpen')} manage />
          </Section>
          {done.length > 0 && (
            <Section title={t('quests.completed')}>
              <QuestList campaignId={campaignId} quests={done} language={language} />
            </Section>
          )}
        </>
      )}
    </div>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  const id = useId()
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <h2 id={id} className="text-xl">
        {title}
      </h2>
      {children}
    </section>
  )
}

interface QuestListProps {
  campaignId: string
  quests: Quest[]
  language: string | undefined
  empty?: string
  /** Open quests: pause, edit, abandon, objectives by hand (FP-143). */
  manage?: boolean
}

function QuestList({ campaignId, quests, language, empty, manage = false }: QuestListProps) {
  if (quests.length === 0) return <p className="text-text-muted">{empty}</p>
  return (
    <ul className="flex flex-col gap-3">
      {quests.map((quest) => (
        <li key={quest.id}>
          <QuestCard campaignId={campaignId} quest={quest} language={language} manage={manage} />
        </li>
      ))}
    </ul>
  )
}

function QuestCard({ campaignId, quest, language, manage }: { campaignId: string; quest: Quest; language: string | undefined; manage: boolean }) {
  const { t } = useTranslation()
  const id = useId()
  const complete = useCompleteObjective(campaignId)
  // FP-053: a quest's time limit is the countdown named like it (the story keeps both)
  const deadline = useScene(campaignId).data?.trackers?.find(
    (line) => line.tracker.kind === 'countdown' && line.tracker.name.trim().toLowerCase() === quest.name.trim().toLowerCase(),
  )
  return (
    <article aria-labelledby={id} className="flex flex-col gap-2 rounded-lg border border-border-subtle bg-surface-raised p-4">
      <h3 className="flex flex-wrap items-center gap-2 text-lg">
        <span id={id} lang={language}>
          {quest.name}
        </span>
        {quest.paused && <Badge tone="warning">{t('quests.paused')}</Badge>}
        {!quest.completed && deadline?.remaining_minutes != null && <Deadline remaining={deadline.remaining_minutes} />}
        {quest.completed && (
          <Badge tone="success" icon="✓">
            {t('quests.done')}
          </Badge>
        )}
      </h3>
      <QuestDetails
        quest={quest}
        language={language}
        onComplete={manage ? (objectiveId) => !complete.isPending && complete.mutate({ questId: quest.id, objectiveId }) : undefined}
      />
      {complete.isError && <RefusalError error={complete.error} prefix="quests.refused" />}
      {manage && <QuestActions campaignId={campaignId} quest={quest} language={language} />}
    </article>
  )
}
