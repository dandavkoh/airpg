import { useTranslation } from 'react-i18next'
import type { Quest } from '../../api/queries/adventure'
import { Badge } from '../../design/primitives/Badge'
import { Button } from '../../design/primitives/Button'

interface QuestDetailsProps {
  quest: Quest
  language: string | undefined
  /** FP-143: ticks an open objective by hand; without it the objectives are read only. */
  onComplete?: (objectiveId: string) => void
}

/** FP-090: description, objectives (optional, done) and rewards; secret notes stay hidden. */
export function QuestDetails({ quest, language, onComplete }: QuestDetailsProps) {
  const { t } = useTranslation()
  const { rewards } = quest
  const hasRewards = rewards.xp > 0 || rewards.currency > 0 || rewards.items.length > 0
  return (
    <div className="flex flex-col gap-2 font-ui text-sm">
      {quest.description && (
        <p lang={language} className="font-narrative text-base">
          {quest.description}
        </p>
      )}
      {quest.objectives.length > 0 && (
        <ul aria-label={t('quests.objectives')} className="flex flex-col gap-1">
          {quest.objectives.map((objective) => (
            <li key={objective.id} className="flex flex-wrap items-baseline gap-2">
              <span aria-hidden="true">{objective.completed ? '☑' : '☐'}</span>
              <span lang={language} className={objective.completed ? 'text-text-muted line-through' : ''}>
                {objective.description}
              </span>
              {objective.completed && <span className="sr-only">{t('quests.done')}</span>}
              {objective.optional && <Badge>{t('quests.optional')}</Badge>}
              {onComplete && !objective.completed && (
                <Button variant="ghost" aria-label={t('quests.markDoneOf', { name: objective.description })} onClick={() => onComplete(objective.id)}>
                  {t('quests.markDone')}
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {hasRewards && (
        <p>
          <span className="font-semibold">{t('quests.rewards')}</span>{' '}
          {[
            rewards.xp > 0 && t('quests.xp', { count: rewards.xp }),
            rewards.currency > 0 && t('quests.currency', { count: rewards.currency }),
            ...rewards.items,
          ]
            .filter(Boolean)
            .join(' · ')}
        </p>
      )}
    </div>
  )
}
