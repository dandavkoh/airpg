import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'
import { useScene } from '../../api/queries/adventure'
import { useSheet, type CharacterSheet } from '../../api/queries/character'
import { groupByType } from '../../design/game/abilityGroups'
import { buttonClass } from '../../design/primitives/Button'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Panel } from '../../design/primitives/Panel'
import { Skeleton } from '../../design/primitives/Skeleton'
import { whole } from '../../lib/numbers'

/** The rules' default maximum is "infinity", sent as a huge number: shown as no limit. */
const NO_LIMIT = Number.MAX_SAFE_INTEGER

/**
 * Route `/campaigns/:campaignId/stats` (FP-159, legacy `player-stats.njk`): the player's numbers at a
 * glance — basic information, health and experience, point pools, attributes, skills, abilities, status.
 * Every number comes from the backend's sheet; nothing is computed here.
 */
export function StatsPage() {
  const { campaignId = '' } = useParams()
  const { t } = useTranslation()
  const sheet = useSheet(campaignId)
  const language = useScene(campaignId).data?.language ?? 'en'
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-3xl">{t('stats.title')}</h1>
      {sheet.isPending && <Skeleton lines={8} />}
      {sheet.isError && <ErrorState error={sheet.error} onRetry={() => void sheet.refetch()} />}
      {sheet.data && <Stats campaignId={campaignId} sheet={sheet.data} language={language} />}
    </div>
  )
}

function Rows({ caption, rows }: { caption: string; rows: [string, string][] }) {
  return (
    <table className="w-full border-collapse font-ui">
      <caption className="sr-only">{caption}</caption>
      <tbody>
        {rows.map(([label, value]) => (
          <tr key={label} className="border-b border-border-subtle last:border-0">
            <th scope="row" className="py-1 pr-2 text-left font-normal text-text-muted">
              {label}
            </th>
            <td className="px-2 text-right font-semibold break-words">{value}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function Stats({ campaignId, sheet, language }: { campaignId: string; sheet: CharacterSheet; language: string }) {
  const { t, i18n } = useTranslation()
  const n = (value: number) => whole(value, i18n.language)
  const max = (value: number) => (value >= NO_LIMIT ? t('stats.noLimit') : n(value))
  const { player, points } = sheet
  const values = (lines: readonly { label: string; base: number; value: number }[]): [string, string][] =>
    lines.map((line) => [line.label, line.base === line.value ? n(line.value) : t('stats.baseTo', { base: n(line.base), value: n(line.value) })])
  return (
    <>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <Panel heading={t('stats.basic')}>
          <Rows
            caption={t('stats.basic')}
            rows={[
              [t('stats.name'), player.name],
              [t('stats.level'), n(player.level)],
              [t('stats.kind'), [player.race, player.class_name].filter(Boolean).join(' · ') || '–'],
              [t('stats.currency'), n(player.currency ?? 0)],
            ]}
          />
        </Panel>
        <Panel heading={t('stats.vitality')}>
          <Rows
            caption={t('stats.vitality')}
            rows={[
              [t('character.health'), t('character.ofMax', { value: n(player.health), max: n(sheet.max_health) })],
              [t('character.experience'), t('character.ofMax', { value: n(player.experience), max: n(sheet.xp_threshold) })],
              ...sheet.needs.map((need): [string, string] => [need.name, t('character.ofMax', { value: n(need.value), max: n(need.max) })]),
            ]}
          />
        </Panel>
        <Panel heading={t('stats.points')}>
          <Rows
            caption={t('stats.points')}
            rows={[
              [t('stats.attributePoints'), t('stats.freeOf', { free: n(points.attribute_remaining), total: n(points.attribute_total) })],
              [t('stats.skillPoints'), t('stats.freeOf', { free: n(points.skill_remaining), total: n(points.skill_total) })],
              [t('stats.maxAttribute'), max(points.max_attribute)],
              [t('stats.maxSkill'), max(points.max_skill)],
            ]}
          />
        </Panel>
        <Panel heading={t('stats.status')}>
          {player.status_effects.length === 0 ? (
            <p className="text-text-muted">{t('character.status.none')}</p>
          ) : (
            <ul lang={language} className="list-disc ps-5">
              {player.status_effects.map((effect) => (
                <li key={effect.id}>{effect.name}</li>
              ))}
            </ul>
          )}
        </Panel>
        <Panel heading={t('character.attributes')}>
          <Rows caption={t('character.attributes')} rows={values(sheet.attributes)} />
        </Panel>
        <Panel heading={t('character.skills')}>
          <Rows caption={t('character.skills')} rows={values(sheet.skills)} />
        </Panel>
        <Panel heading={t('character.abilities')}>
          <Rows
            caption={t('character.abilities')}
            rows={groupByType(player.abilities).map((group): [string, string] => [t(`abilities.types.${group.type}`, { defaultValue: group.type }), n(group.abilities.length)])}
          />
        </Panel>
      </div>
      <div>
        <Link to={`/campaigns/${encodeURIComponent(campaignId)}/character`} className={buttonClass('secondary')}>
          {t('stats.toSheet')}
        </Link>
      </div>
    </>
  )
}
