import type { ReactElement } from 'react'
import { useTranslation } from 'react-i18next'
import { useLocation } from '../../api/queries/adventure'
import { useActor } from '../../api/queries/gameMaster'
import { Tooltip } from '../primitives/Tooltip'

interface EntityTooltipProps {
  campaignId: string
  kind: 'actor' | 'location'
  id: string
  language: string
  /** A focusable element (link, button) naming the character or place. */
  children: ReactElement
}

/**
 * FP-157 (legacy entity tooltips): a character's or place's short description on hover and focus. Loaded
 * only when the tooltip opens; supplementary, the full view is one click away.
 */
export function EntityTooltip({ campaignId, kind, id, language, children }: EntityTooltipProps) {
  return (
    <Tooltip content={kind === 'actor' ? <ActorTip campaignId={campaignId} id={id} language={language} /> : <PlaceTip campaignId={campaignId} id={id} language={language} />}>
      {children}
    </Tooltip>
  )
}

interface TipProps {
  campaignId: string
  id: string
  language: string
}

function ActorTip({ campaignId, id, language }: TipProps) {
  const { t } = useTranslation()
  const actor = useActor(campaignId, id).data
  if (!actor) return <span>{t('ui.loading')}</span>
  const kind = [actor.race, actor.class_name].filter(Boolean).join(' · ')
  return (
    <span lang={language} className="flex flex-col gap-1">
      <strong>{actor.name}</strong>
      <span className="font-ui text-text-muted">
        {t('character.level', { level: actor.level })}
        {kind && ` · ${kind}`}
      </span>
      {actor.short_description && <span>{actor.short_description}</span>}
    </span>
  )
}

function PlaceTip({ campaignId, id, language }: TipProps) {
  const { t } = useTranslation()
  const place = useLocation(campaignId, id).data
  if (!place) return <span>{t('ui.loading')}</span>
  return (
    <span lang={language} className="flex flex-col gap-1">
      <strong>{place.name}</strong>
      {(place.short_description || place.description) && <span>{place.short_description || place.description}</span>}
    </span>
  )
}
