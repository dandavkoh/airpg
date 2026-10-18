import { useTranslation } from 'react-i18next'
import { useParams, useSearchParams } from 'react-router'
import { useScene } from '../../api/queries/adventure'
import { useAbilitySelection, useIncreaseSkill, useSheet, type CharacterSheet } from '../../api/queries/character'
import { Badge } from '../../design/primitives/Badge'
import { Button } from '../../design/primitives/Button'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Meter } from '../../design/primitives/Meter'
import { Panel } from '../../design/primitives/Panel'
import { Skeleton } from '../../design/primitives/Skeleton'
import { CHOICE_PARAM } from '../../lib/choice'
import { Equipment } from './Equipment'
import { minutes, whole } from './numbers'
import { ValueTable } from './ValueTable'

/** Route `/campaigns/:campaignId/character` (FP-141): values, needs, status, abilities, gear. */
export function CharacterPage() {
  const { campaignId = '' } = useParams()
  const { t } = useTranslation()
  const sheet = useSheet(campaignId)
  const language = useScene(campaignId).data?.language ?? 'en'

  if (sheet.isError) {
    return (
      <>
        <h1 className="text-2xl">{t('character.title')}</h1>
        <ErrorState error={sheet.error} onRetry={() => void sheet.refetch()} />
      </>
    )
  }
  if (!sheet.data) {
    return (
      <>
        <h1 className="text-2xl">{t('character.title')}</h1>
        <Skeleton lines={8} />
      </>
    )
  }
  return <Sheet campaignId={campaignId} sheet={sheet.data} language={language} />
}

function Sheet({ campaignId, sheet, language }: { campaignId: string; sheet: CharacterSheet; language: string }) {
  const { t, i18n } = useTranslation()
  const { player } = sheet
  const ui = i18n.language
  const raise = useIncreaseSkill(campaignId)
  const free = sheet.points.skill_remaining
  const kind = [player.race, player.class_name].filter(Boolean).join(' · ')

  return (
    <div className="flex flex-col gap-4">
      <header className="flex flex-col gap-1">
        <h1 lang={language} className="text-3xl">
          {player.name}
        </h1>
        <p className="font-ui text-text-muted">
          {t('character.level', { level: player.level })}
          {kind && (
            <>
              {' · '}
              <span lang={language}>{kind}</span>
            </>
          )}
        </p>
      </header>
      <PendingAbilities campaignId={campaignId} />
      <div className="grid gap-4 md:grid-cols-2">
        <Panel heading={t('character.condition')}>
          <div className="flex flex-col gap-3">
            <Meter
              label={t('character.health')}
              value={player.health}
              max={sheet.max_health}
              valueText={t('character.ofMax', { value: whole(player.health, ui), max: whole(sheet.max_health, ui) })}
              tone="danger"
            />
            <Meter
              label={t('character.experience')}
              value={player.experience}
              max={sheet.xp_threshold}
              valueText={t('character.ofMax', {
                value: whole(player.experience, ui),
                max: whole(sheet.xp_threshold, ui),
              })}
              tone="ai"
            />
            {sheet.needs.map((need) => (
              <Meter
                key={need.id}
                label={need.name}
                value={need.value}
                min={need.min}
                max={need.max}
                valueText={
                  need.state
                    ? t('character.needState', { state: need.state.name, value: whole(need.value, ui), max: whole(need.max, ui) })
                    : t('character.ofMax', { value: whole(need.value, ui), max: whole(need.max, ui) })
                }
                tone="info"
              />
            ))}
          </div>
        </Panel>
        <Panel heading={t('character.status.title')}>
          {player.status_effects.length === 0 ? (
            <p className="text-text-muted">{t('character.status.none')}</p>
          ) : (
            <ul className="flex flex-col gap-2">
              {player.status_effects.map((effect) => (
                <li key={effect.id}>
                  <span lang={language} className="font-semibold">
                    {effect.name}
                  </span>{' '}
                  <span className="font-ui text-sm text-text-muted">
                    {effect.remaining_minutes == null
                      ? t('character.status.lasting')
                      : t('character.status.remaining', { time: minutes(effect.remaining_minutes, ui) })}
                  </span>
                  <p lang={language} className="text-sm">
                    {effect.description}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </Panel>
        <Panel heading={t('character.attributes')}>
          <ValueTable caption={t('character.attributes')} lines={sheet.attributes} />
        </Panel>
        <Panel heading={t('character.skills')}>
          <p className="mb-2 font-ui text-sm">{t('character.freeSkillPoints', { count: free })}</p>
          <ValueTable
            caption={t('character.skills')}
            lines={sheet.skills}
            action={(line) => (
              <Button
                variant="ghost"
                className="px-2"
                aria-label={t('character.raise', { name: line.label })}
                aria-disabled={free <= 0 || raise.isPending}
                onClick={() => free > 0 && !raise.isPending && raise.mutate(line.id)}
              >
                <span aria-hidden="true">+</span>
              </Button>
            )}
          />
          {raise.isError && <ErrorState error={raise.error} />}
        </Panel>
      </div>
      <Panel heading={t('character.abilities')}>
        {player.abilities.length === 0 ? (
          <p className="text-text-muted">{t('character.noAbilities')}</p>
        ) : (
          <ul className="grid gap-3 md:grid-cols-2">
            {player.abilities.map((ability) => (
              <li key={`${ability.level}-${ability.name}`}>
                <span lang={language} className="font-semibold">
                  {ability.name}
                </span>{' '}
                <Badge>{t('abilities.meta', { type: ability.type || t('abilities.untyped'), level: ability.level })}</Badge>
                {(ability.short_description || ability.description) && (
                  <p lang={language} className="text-sm">
                    {ability.short_description || ability.description}
                  </p>
                )}
              </li>
            ))}
          </ul>
        )}
      </Panel>
      <Equipment campaignId={campaignId} sheet={sheet} language={language} />
    </div>
  )
}

/** FP-034: shown only while a level waits for its abilities; opens the choice dialog. */
function PendingAbilities({ campaignId }: { campaignId: string }) {
  const { t } = useTranslation()
  const selection = useAbilitySelection(campaignId)
  const [, setParams] = useSearchParams()
  if (!selection.data) return null
  return (
    <div role="status" className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-accent-action bg-surface-raised p-4">
      <p>{t('abilities.waiting', { level: selection.data.level })}</p>
      <Button onClick={() => setParams({ [CHOICE_PARAM]: 'ability_selection' })}>{t('abilities.open')}</Button>
    </div>
  )
}
