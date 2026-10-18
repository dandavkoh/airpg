import { useTranslation } from 'react-i18next'
import { useLocation, type HistoryEntry } from '../../api/queries/adventure'
import { TextReveal } from '../../design/effects/TextReveal'
import { paragraphs } from './paragraphs'

interface StoryEntryProps {
  campaignId: string
  entry: HistoryEntry
  language: string
  animate: boolean
}

/** One history entry: narration in the campaign language, the player's action set apart, notes muted. */
export function StoryEntry({ campaignId, entry, language, animate }: StoryEntryProps) {
  const { t } = useTranslation()
  if (entry.kind === 'move' && entry.location_id) {
    return <MoveEntry campaignId={campaignId} locationId={entry.location_id} />
  }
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
  return (
    <div className="flex flex-col gap-3 rounded-lg bg-surface-reading px-5 py-4 font-narrative text-lg leading-relaxed text-text-on-reading">
      {paragraphs(entry.content).map((text, index) => (
        <TextReveal key={index} lang={language} animate={animate}>
          {text}
        </TextReveal>
      ))}
    </div>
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
