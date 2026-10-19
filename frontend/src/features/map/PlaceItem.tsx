import { useId, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import type { components } from '../../api/schema'
import { Badge } from '../../design/primitives/Badge'
import { Button } from '../../design/primitives/Button'

type MapNode = components['schemas']['MapNode']

interface PlaceItemProps {
  place: MapNode
  language: string
  /** Extra lines, e.g. the ways out or the region. */
  children?: ReactNode
  onTravel: () => void
  onFavorite: (favorite: boolean) => void
}

/** One place of the list alternative (FP-146): state as text, travel and favorite as buttons. */
export function PlaceItem({ place, language, children, onTravel, onFavorite }: PlaceItemProps) {
  const { t } = useTranslation()
  const id = useId()
  return (
    <li id={`place-${place.id}`} aria-labelledby={id} tabIndex={-1} className="flex flex-col gap-2 rounded-md border border-border-subtle p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span id={id} lang={language} className="font-semibold">
          {place.name}
        </span>
        {place.here && (
          <Badge tone="success" icon="★">
            {t('map.here')}
          </Badge>
        )}
        {place.favorite && <Badge icon="♥">{t('map.favorite')}</Badge>}
        {place.stub && <Badge tone="info">{t('map.unexplored')}</Badge>}
        {!place.stub && !place.visited && <Badge>{t('map.notVisited')}</Badge>}
      </div>
      {children}
      <div className="flex flex-wrap gap-2">
        {place.visited && !place.here && (
          <Button variant="secondary" aria-label={t('map.travelTo', { name: place.name })} onClick={onTravel}>
            {t('map.travelShort')}
          </Button>
        )}
        {!place.stub && (
          <Button
            variant="ghost"
            aria-label={place.favorite ? t('map.unfavoriteOf', { name: place.name }) : t('map.favoriteOf', { name: place.name })}
            onClick={() => onFavorite(!place.favorite)}
          >
            {place.favorite ? t('map.unfavorite') : t('map.makeFavorite')}
          </Button>
        )}
      </div>
    </li>
  )
}
