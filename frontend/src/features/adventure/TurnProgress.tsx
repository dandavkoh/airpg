import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Button } from '../../design/primitives/Button'
import type { LiveTurn } from './useTurn'

interface TurnProgressProps {
  live: LiveTurn
  onCancel: () => void
  onAnswer: (value: string) => void
  /** Campaign language (BCP-47) of the AI's question or reason. */
  language: string
}

/** The running turn's phase, its cancel button, and the answer a waiting turn asks for (FP-005, FP-019). */
export function TurnProgress({ live, onCancel, onAnswer, language }: TurnProgressProps) {
  const { t } = useTranslation()
  const [answer, setAnswer] = useState('')
  return (
    <div className="flex flex-col gap-2 font-ui">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p role="status" className="flex items-center gap-2 text-accent-ai">
          <span aria-hidden="true" className="animate-pulse motion-reduce:animate-none">
            ●
          </span>
          {t(`adventure.phase.${live.phase ?? 'starting'}`)}
        </p>
        <Button variant="ghost" onClick={onCancel}>
          {t('adventure.cancelTurn')}
        </Button>
      </div>
      {live.awaiting && (
        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(event) => {
            event.preventDefault()
            if (answer.trim()) onAnswer(answer.trim())
            setAnswer('')
          }}
        >
          <label className="flex grow flex-col gap-1">
            <span>
              {live.awaiting.kind === 'roll' && live.awaiting.subject
                ? t('adventure.awaiting.rollFor', { subject: live.awaiting.subject })
                : t(`adventure.awaiting.${live.awaiting.kind}`)}
            </span>
            {/* the AI's question or reason, in the campaign language */}
            <span className="text-sm text-text-muted" lang={language}>
              {live.awaiting.prompt}
            </span>
            <input
              value={answer}
              onChange={(event) => setAnswer(event.target.value)}
              inputMode={live.awaiting.kind === 'roll' ? 'numeric' : undefined}
              className="min-h-11 rounded-md border border-border-strong bg-surface-raised px-3 text-text-primary"
            />
          </label>
          <Button type="submit">{t('adventure.answer')}</Button>
        </form>
      )}
    </div>
  )
}
