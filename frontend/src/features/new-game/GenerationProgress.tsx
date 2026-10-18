import { useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import type { ProgressEvent } from '../../api/sse'
import { Button } from '../../design/primitives/Button'

const ENDS: ReadonlySet<ProgressEvent['step']> = new Set(['receiving', 'done', 'failed'])

interface GenerationProgressProps {
  events: readonly ProgressEvent[]
  onCancel: () => void
}

/** The generation's named phases as they arrive (TI-14), characters received, and a way out. */
export function GenerationProgress({ events, onCancel }: GenerationProgressProps) {
  const { t } = useTranslation()
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => heading.current?.focus(), [])
  const phases = events.filter((event) => !ENDS.has(event.step))
  const latest = events.at(-1)
  const receiving = latest?.step === 'receiving' ? latest.chars : null
  return (
    <section aria-labelledby="generation-title" className="flex max-w-prose flex-col gap-5">
      <h2 id="generation-title" ref={heading} tabIndex={-1} className="text-2xl">
        {t('newGame.progress.title')}
      </h2>
      <p className="text-text-muted">{t('newGame.summary.duration')}</p>
      <ol aria-label={t('newGame.progress.phases')} className="flex flex-col gap-2 font-ui">
        {phases.map((event, index) => {
          const current = index === phases.length - 1
          return (
            <li key={`${event.step}-${index}`} aria-current={current ? 'step' : undefined} className="flex gap-2">
              <span aria-hidden="true" className={current ? 'text-accent-ai' : 'text-status-success'}>
                {current ? '…' : '✓'}
              </span>
              {t(`newGame.progress.${event.step}`, { name: event.name })}
            </li>
          )
        })}
      </ol>
      <p role="status" className="font-ui text-sm text-accent-ai">
        {receiving === null ? t('newGame.progress.waiting') : t('newGame.progress.receiving', { count: receiving })}
      </p>
      <div>
        <Button variant="secondary" onClick={onCancel}>
          {t('newGame.progress.cancel')}
        </Button>
      </div>
    </section>
  )
}
