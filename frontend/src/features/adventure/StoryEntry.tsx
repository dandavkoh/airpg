import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { useLocation, type HistoryEntry } from '../../api/queries/adventure'
import { useWorldNews } from '../../api/queries/worldNews'
import { TextReveal } from '../../design/effects/TextReveal'
import { WhileAwayText } from '../../design/game/WhileAwayText'
import { paragraphs } from './paragraphs'

interface StoryEntryProps {
  campaignId: string
  entry: HistoryEntry
  language: string
  animate: boolean
  /** Shown after the entry, e.g. the attack cards of an NPC turn. */
  children?: ReactNode
}

/** One history entry: narration in the campaign language, the player's action set apart, notes muted. */
export function StoryEntry({ campaignId, entry, language, animate, children }: StoryEntryProps) {
  const { t } = useTranslation()
  if (entry.kind === 'move' && entry.location_id) {
    return <MoveEntry campaignId={campaignId} locationId={entry.location_id} />
  }
  if (entry.kind === 'while-away') return <WhileAwayEntry campaignId={campaignId} entry={entry} />
  if (entry.role === 'user') {
    return (
      <div className="ms-auto max-w-prose rounded-lg border-s-4 border-accent-action bg-surface-raised px-4 py-2 font-ui">
        <span className="block text-xs text-text-muted">{t('adventure.you')}</span>
        <p lang={language} className="whitespace-pre-line">
          {entry.content}
        </p>
      </div>
    )
  }
  if (entry.role === 'system') {
    return (
      <p lang={language} className="font-ui text-sm text-text-muted italic">
        {entry.content}
      </p>
    )
  }
  const narration = (
    <div className="flex flex-col gap-3 rounded-lg bg-surface-reading px-5 py-4 font-narrative text-lg leading-relaxed text-text-on-reading">
      {paragraphs(entry.content).map((text, index) => (
        <TextReveal key={index} lang={language} animate={animate}>
          {text}
        </TextReveal>
      ))}
    </div>
  )
  if (entry.kind === 'npc-turn') {
    // FP-096: what the others did after the player's action, set apart from the player's narration
    return (
      <section aria-label={t('adventure.npcTurn')} className="flex flex-col gap-2 border-s-4 border-accent-highlight ps-3">
        <span className="font-ui text-xs text-text-muted">{t('adventure.npcTurn')}</span>
        {narration}
        {children}
      </section>
    )
  }
  return (
    <>
      {narration}
      {children}
    </>
  )
}

function MoveEntry({ campaignId, locationId }: { campaignId: string; locationId: string }) {
  const { t } = useTranslation()
  const location = useLocation(campaignId, locationId)
  return (
    <p className="text-center font-ui text-sm text-text-muted">
      {t('adventure.moved', { place: location.data?.name ?? locationId })}
    </p>
  )
}

/** FP-028: the backend's report as a sentence, with names from the world news. */
function WhileAwayEntry({ campaignId, entry }: { campaignId: string; entry: HistoryEntry }) {
  const names = useWorldNews(campaignId).data?.names ?? {}
  const place = entry.location_id ? (names[entry.location_id] ?? entry.location_id) : ''
  return (
    <p className="rounded-md border-s-4 border-accent-highlight bg-surface-raised px-4 py-2 font-ui text-sm">
      <WhileAwayText content={entry.content} place={place} names={names} />
    </p>
  )
}
