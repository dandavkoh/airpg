import { useQueries } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { apiRequest } from '../../api/client'
import { mapKeys, useSetFavorite, useWorldMap, type RegionMap } from '../../api/queries/map'
import { EmptyState } from '../../design/primitives/EmptyState'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Skeleton } from '../../design/primitives/Skeleton'
import { PlaceItem } from './PlaceItem'

interface FavoritesViewProps {
  campaignId: string
  language: string
  onTravel: (place: { id: string; name: string }) => void
}

/** FP-148 (legacy favorites tab): favorite places of every visited region, to travel to directly. */
export function FavoritesView({ campaignId, language, onTravel }: FavoritesViewProps) {
  const { t } = useTranslation()
  const world = useWorldMap(campaignId)
  const favorite = useSetFavorite(campaignId)
  const visited = world.data?.regions.filter((r) => r.visited && !r.pending) ?? []
  const maps = useQueries({
    queries: visited.map((region) => ({
      queryKey: mapKeys.region(campaignId, region.id),
      queryFn: ({ signal }: { signal: AbortSignal }) =>
        apiRequest<RegionMap>(`/campaigns/${encodeURIComponent(campaignId)}/map/region?region_id=${encodeURIComponent(region.id)}`, { signal }),
    })),
  })
  if (world.isPending || maps.some((m) => m.isPending)) return <Skeleton lines={4} />
  const failed = world.error ?? maps.find((m) => m.isError)?.error
  if (failed) return <ErrorState error={failed} />
  const regionName = (id: string) => world.data?.regions.find((r) => r.id === id)?.name ?? id
  const places = maps.flatMap((m) => m.data?.nodes ?? []).filter((n) => n.favorite)
  if (places.length === 0) return <EmptyState title={t('map.noFavorites')} description={t('map.noFavoritesHint')} />
  return (
    <ul aria-label={t('map.favorites')} className="grid gap-3 md:grid-cols-2">
      {places.map((place) => (
        <PlaceItem
          key={place.id}
          place={place}
          language={language}
          onTravel={() => onTravel({ id: place.id, name: place.name })}
          onFavorite={(next) => !favorite.isPending && favorite.mutate({ locationId: place.id, favorite: next })}
        >
          <p lang={language} className="text-sm text-text-muted">
            {regionName(place.region_id)}
          </p>
        </PlaceItem>
      ))}
    </ul>
  )
}
