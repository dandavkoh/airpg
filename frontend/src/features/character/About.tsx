import { useTranslation } from 'react-i18next'
import type { CharacterSheet } from '../../api/queries/character'
import { useFactions } from '../../api/queries/people'
import { Meter } from '../../design/primitives/Meter'
import { Panel } from '../../design/primitives/Panel'
import { whole } from '../../lib/numbers'

interface AboutProps {
  campaignId: string
  sheet: CharacterSheet
  language: string
}

/**
 * FP-142 (legacy NPC view): who another character is — description, faction, goals and memories (folded) — and how
 * they feel about the player (FP-040). Labels of the feelings come from the backend.
 */
export function About({ campaignId, sheet, language }: AboutProps) {
  const { t, i18n } = useTranslation()
  const factions = useFactions(campaignId)
  const { player: actor, feelings = [] } = sheet
  const faction = actor.faction_id ? (factions.data?.find((f) => f.id === actor.faction_id)?.name ?? actor.faction_id) : null
  const goals = actor.personality?.goals ?? []
  const memories = actor.important_memories ?? []
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Panel heading={t('character.about.title')}>
        <div className="flex flex-col gap-3">
          {actor.description && (
            <p lang={language} className="font-narrative">
              {actor.description}
            </p>
          )}
          {faction && (
            <p className="font-ui">
              <span className="text-text-muted">{t('character.about.faction')}</span>{' '}
              <span lang={language}>{faction}</span>
            </p>
          )}
          {goals.length > 0 && (
            <details>
              <summary className="cursor-pointer font-ui font-semibold">
                {t('character.about.goals')} ({goals.length})
              </summary>
              <ul lang={language} className="mt-1 list-disc ps-5">
                {goals.map((goal) => (
                  <li key={goal}>{goal}</li>
                ))}
              </ul>
            </details>
          )}
          {memories.length > 0 && (
            <details>
              <summary className="cursor-pointer font-ui font-semibold">
                {t('character.about.memories')} ({memories.length})
              </summary>
              <ul lang={language} className="mt-1 list-disc ps-5">
                {memories.map((memory) => (
                  <li key={memory}>{memory}</li>
                ))}
              </ul>
            </details>
          )}
        </div>
      </Panel>
      <Panel heading={t('character.about.feelings')}>
        {feelings.length === 0 ? (
          <p className="text-text-muted">{t('character.about.noFeelings')}</p>
        ) : (
          <div className="flex flex-col gap-3">
            {feelings.map((feeling) => (
              <div key={feeling.kind}>
                <Meter
                  label={t(`character.about.kind.${feeling.kind}`, { defaultValue: feeling.kind })}
                  value={feeling.value}
                  min={feeling.min}
                  max={feeling.max}
                  valueText={whole(feeling.value, i18n.language)}
                  tone="ai"
                />
                {/* threshold text of the legacy disposition definitions (English world data) */}
                <p lang="en" className="text-sm text-text-muted">
                  {feeling.label}
                </p>
              </div>
            ))}
          </div>
        )}
      </Panel>
    </div>
  )
}
