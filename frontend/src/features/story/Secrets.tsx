import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useMysteries, usePlot } from '../../api/queries/story'
import { Badge } from '../../design/primitives/Badge'
import { EmptyState } from '../../design/primitives/EmptyState'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Meter } from '../../design/primitives/Meter'
import { Skeleton } from '../../design/primitives/Skeleton'
import { SearchForm } from './SearchForm'

/** Tonal scale per axis (FP-093, `PlotPlan`): 1–5. */
const TONE_MIN = 1
const TONE_MAX = 5

interface SecretProps {
  campaignId: string
  language: string
}

/** FP-094 (legacy "Mystery Boxes"): threads and boxes the narrator keeps; game master mode only. */
export function Mysteries({ campaignId, language }: SecretProps) {
  const { t } = useTranslation()
  const [q, setQ] = useState('')
  const view = useMysteries(campaignId, q, true)
  return (
    <div className="flex flex-col gap-3">
      <SearchForm label={t('story.searchMysteries')} onSearch={setQ} />
      {view.isPending && <Skeleton lines={4} />}
      {view.isError && <ErrorState error={view.error} onRetry={() => void view.refetch()} />}
      {view.data &&
        (view.data.threads.length + view.data.boxes.length === 0 ? (
          <EmptyState title={t('story.noMysteries')} />
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            <section aria-label={t('story.threads')} className="flex flex-col gap-2">
              <h3 className="font-semibold">{t('story.threads')}</h3>
              {view.data.threads.map((thread) => (
                <article key={thread.id} lang={language} className="rounded-md border border-border-subtle p-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold">{thread.name}</span>
                    <Badge tone={thread.status === 'active' ? 'ai' : 'neutral'}>{t(`story.thread.${thread.status ?? 'active'}`)}</Badge>
                  </div>
                  <p className="text-sm">{thread.summary}</p>
                </article>
              ))}
            </section>
            <section aria-label={t('story.boxes')} className="flex flex-col gap-2">
              <h3 className="font-semibold">{t('story.boxes')}</h3>
              {view.data.boxes.map((box) => (
                <article key={box.id} lang={language} className="rounded-md border border-border-subtle p-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold">{box.name}</span>
                    {box.resolved && <Badge tone="success">{t('story.resolved')}</Badge>}
                  </div>
                  <p className="text-sm">{box.text}</p>
                </article>
              ))}
            </section>
          </div>
        ))}
    </div>
  )
}

/** FP-093, FP-161 `/plot_analysis`: the plot notes (summary, possible developments, tone); game master mode only. */
export function PlotNotes({ campaignId, language }: SecretProps) {
  const { t, i18n } = useTranslation()
  const plot = usePlot(campaignId, true)
  if (plot.isPending) return <Skeleton lines={4} />
  if (plot.isError) return <ErrorState error={plot.error} onRetry={() => void plot.refetch()} />
  const { summary = '', upcoming = [], tone = {} } = plot.data
  if (!summary && upcoming.length === 0) return <EmptyState title={t('story.noPlot')} description={t('story.noPlotHint')} />
  return (
    <div className="flex flex-col gap-4">
      <p lang={language} className="font-narrative">
        {summary}
      </p>
      {upcoming.length > 0 && (
        <section aria-label={t('story.upcoming')}>
          <h3 className="font-semibold">{t('story.upcoming')}</h3>
          <ul lang={language} className="list-disc ps-5">
            {upcoming.map((next) => (
              <li key={next}>{next}</li>
            ))}
          </ul>
        </section>
      )}
      {Object.entries(tone).map(([axis, value]) => (
        <Meter key={axis} label={axis} value={value} min={TONE_MIN} max={TONE_MAX} valueText={new Intl.NumberFormat(i18n.language).format(value)} tone="ai" />
      ))}
    </div>
  )
}
