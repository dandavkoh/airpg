import { useId } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'
import { useCalendar, useScene } from '../../api/queries/adventure'
import { useWorldNews, type WorldNews } from '../../api/queries/worldNews'
import type { components } from '../../api/schema'
import { WhileAwayText } from '../../design/game/WhileAwayText'
import { Badge } from '../../design/primitives/Badge'
import { buttonClass } from '../../design/primitives/Button'
import { EmptyState } from '../../design/primitives/EmptyState'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Panel } from '../../design/primitives/Panel'
import { Skeleton } from '../../design/primitives/Skeleton'
import { momentText } from '../../lib/gameTime'

type GameTime = components['schemas']['GameTime']
type Item = WorldNews['items'][number]

/**
 * Route `/campaigns/:campaignId/news` (NF-14, FP-028): the living world as the player knows it — what
 * they saw come and go, what they were told on returning to a place, and where they last saw people.
 */
export function WorldNewsPage() {
  const { campaignId = '' } = useParams()
  const { t, i18n } = useTranslation()
  const news = useWorldNews(campaignId)
  const calendar = useCalendar(campaignId).data?.calendar
  const language = useScene(campaignId).data?.language ?? 'en'
  const when = (moment: GameTime | null | undefined) => (moment && calendar ? t('news.when', momentText(calendar, moment, i18n.language)) : '')
  if (news.isPending) return <Skeleton lines={6} />
  if (news.isError) return <ErrorState error={news.error} onRetry={() => void news.refetch()} />
  const { items, whereabouts, names } = news.data
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-3xl">{t('news.title')}</h1>
      <p className="max-w-prose text-text-muted">{t('news.intro')}</p>
      <Panel heading={t('news.news')}>
        {items.length === 0 ? (
          <EmptyState title={t('news.none')} description={t('news.noneHint')} />
        ) : (
          <ul aria-label={t('news.news')} className="flex flex-col gap-3">
            {items.map((item) => (
              <NewsEntry key={item.entry.id} item={item} names={names} when={when(item.entry.time)} language={language} />
            ))}
          </ul>
        )}
      </Panel>
      <Panel heading={t('news.lastSeen')}>
        {whereabouts.length === 0 ? (
          <p className="text-text-muted">{t('news.nobodySeen')}</p>
        ) : (
          <ul aria-label={t('news.lastSeen')} className="grid gap-3 md:grid-cols-2">
            {whereabouts.map((w) => (
              <Whereabout key={w.actor_id} campaignId={campaignId} whereabout={w} when={when(w.time)} language={language} />
            ))}
          </ul>
        )}
      </Panel>
    </div>
  )
}

function NewsEntry({ item, names, when, language }: { item: Item; names: Record<string, string>; when: string; language: string }) {
  const { t } = useTranslation()
  const { entry } = item
  const place = entry.location_id ? (names[entry.location_id] ?? entry.location_id) : ''
  const label = item.heard ? t('news.heard') : entry.kind === 'while-away' ? t('news.report') : t('news.seen')
  return (
    <li className="flex flex-col gap-1 rounded-md border border-border-subtle p-3">
      <div className="flex flex-wrap items-center gap-2 font-ui text-sm text-text-muted">
        <Badge tone={item.heard ? 'info' : 'neutral'}>{label}</Badge>
        {place && <span lang={language}>{place}</span>}
        {when && <span>{when}</span>}
      </div>
      <p lang={language}>
        {entry.kind === 'while-away' ? <WhileAwayText content={entry.content} place={place} names={names} /> : entry.content}
      </p>
    </li>
  )
}

interface WhereaboutProps {
  campaignId: string
  whereabout: WorldNews['whereabouts'][number]
  when: string
  language: string
}

function Whereabout({ campaignId, whereabout: w, when, language }: WhereaboutProps) {
  const { t } = useTranslation()
  const id = useId()
  return (
    <li aria-labelledby={id} className="flex flex-col gap-2 rounded-md border border-border-subtle p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span id={id} lang={language} className="font-semibold">
          {w.name}
        </span>
        {w.here && (
          <Badge tone="success" icon="★">
            {t('news.hereNow')}
          </Badge>
        )}
      </div>
      <p className="font-ui text-sm" lang={language}>
        {t('news.seenAt', { place: w.location_name, when })}
      </p>
      <div>
        <Link
          to={`/campaigns/${encodeURIComponent(campaignId)}/characters/${encodeURIComponent(w.actor_id)}`}
          aria-label={t('party.sheetOf', { name: w.name })}
          className={buttonClass('ghost', 'px-2')}
        >
          {t('party.sheet')}
        </Link>
      </div>
    </li>
  )
}
