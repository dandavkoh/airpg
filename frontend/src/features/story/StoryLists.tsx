import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useCalendar, useHistory } from '../../api/queries/adventure'
import { useSceneSummaries, useStoryEvents } from '../../api/queries/story'
import { Badge } from '../../design/primitives/Badge'
import { EmptyState } from '../../design/primitives/EmptyState'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Skeleton } from '../../design/primitives/Skeleton'
import { momentText } from '../../lib/gameTime'
import { SearchForm } from './SearchForm'

interface ListProps {
  campaignId: string
  language: string
}

/** Legacy "Story Entries": the loaded story, filtered by a word for display only. */
export function StoryEntries({ campaignId, language }: ListProps) {
  const { t } = useTranslation()
  const history = useHistory(campaignId)
  const [q, setQ] = useState('')
  if (history.isPending) return <Skeleton lines={6} />
  if (history.isError) return <ErrorState error={history.error} onRetry={() => void history.refetch()} />
  const needle = q.toLowerCase()
  const shown = history.data.filter((entry) => !needle || entry.content.toLowerCase().includes(needle)).reverse()
  return (
    <div className="flex flex-col gap-3">
      <SearchForm label={t('story.searchEntries')} onSearch={setQ} />
      <p className="font-ui text-sm text-text-muted">{t('story.count', { count: shown.length })}</p>
      {shown.length === 0 ? (
        <EmptyState title={t('story.noEntries')} />
      ) : (
        <ol aria-label={t('story.entries')} className="flex flex-col gap-2">
          {shown.map((entry) => (
            <li key={entry.id} className="rounded-md border border-border-subtle p-3">
              <Badge>{t(`story.role.${entry.role}`, { defaultValue: entry.role })}</Badge>
              <p lang={language} className="mt-1 whitespace-pre-line">
                {entry.content}
              </p>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}

/** FP-093: scene summaries with details and quotes, searched on the server. */
export function SceneSummaries({ campaignId, language }: ListProps) {
  const { t } = useTranslation()
  const [q, setQ] = useState('')
  const scenes = useSceneSummaries(campaignId, q)
  return (
    <div className="flex flex-col gap-3">
      <SearchForm label={t('story.searchScenes')} onSearch={setQ} />
      {scenes.isPending && <Skeleton lines={4} />}
      {scenes.isError && <ErrorState error={scenes.error} onRetry={() => void scenes.refetch()} />}
      {scenes.data &&
        (scenes.data.items.length === 0 ? (
          <EmptyState title={t('story.noScenes')} description={t('story.noScenesHint')} />
        ) : (
          <ol aria-label={t('story.scenes')} className="flex flex-col gap-3">
            {scenes.data.items.map((scene) => (
              <li key={scene.start_entry_id} lang={language} className="flex flex-col gap-1 rounded-md border border-border-subtle p-3">
                <p>{scene.summary}</p>
                {(scene.details ?? []).length > 0 && (
                  <ul className="list-disc ps-5 text-sm">
                    {(scene.details ?? []).map((detail) => (
                      <li key={detail}>{detail}</li>
                    ))}
                  </ul>
                )}
                {(scene.quotes ?? []).map((quote) => (
                  <blockquote key={quote.text} className="border-s-2 border-border-strong ps-3 text-sm italic">
                    {t('story.quote', { character: quote.character, text: quote.text })}
                  </blockquote>
                ))}
              </li>
            ))}
          </ol>
        ))}
    </div>
  )
}

/** FP-161 `/scheduled`: what is planned to happen, with its due time in the world's calendar. */
export function ScheduledEvents({ campaignId, language }: ListProps) {
  const { t, i18n } = useTranslation()
  const [q, setQ] = useState('')
  const events = useStoryEvents(campaignId, q)
  const calendar = useCalendar(campaignId).data?.calendar
  return (
    <div className="flex flex-col gap-3">
      <SearchForm label={t('story.searchScheduled')} onSearch={setQ} />
      {events.isPending && <Skeleton lines={4} />}
      {events.isError && <ErrorState error={events.error} onRetry={() => void events.refetch()} />}
      {events.data &&
        (events.data.items.length === 0 ? (
          <EmptyState title={t('story.noScheduled')} />
        ) : (
          <ul aria-label={t('story.scheduled')} className="flex flex-col gap-2">
            {events.data.items.map((event) => (
              <li key={event.id} className="flex flex-col gap-1 rounded-md border border-border-subtle p-3">
                <div className="flex flex-wrap items-center gap-2 font-ui text-sm">
                  <Badge tone={event.status === 'pending' ? 'info' : 'neutral'}>{t(`story.status.${event.status ?? 'pending'}`)}</Badge>
                  {calendar && <span className="text-text-muted">{t('story.due', momentText(calendar, event.due, i18n.language))}</span>}
                </div>
                <p lang={language}>{event.event}</p>
                {event.resolution_summary && (
                  <p lang={language} className="text-sm text-text-muted">
                    {event.resolution_summary}
                  </p>
                )}
              </li>
            ))}
          </ul>
        ))}
    </div>
  )
}
