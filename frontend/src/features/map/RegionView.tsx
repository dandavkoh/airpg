import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useRegionMap, useRemoveExit, useSetFavorite, type WorldMap } from '../../api/queries/map'
import { Badge } from '../../design/primitives/Badge'
import { Button } from '../../design/primitives/Button'
import { ErrorState } from '../../design/primitives/ErrorState'
import { RefusalError } from '../../design/primitives/RefusalError'
import { Skeleton } from '../../design/primitives/Skeleton'
import { shortMinutes } from '../../lib/numbers'
import { Graph, type GraphNode } from '../../design/game/Graph'
import { PlaceItem } from './PlaceItem'
import { WayDialog } from './WayDialog'
import { onePerPair } from '../../lib/graph'
import { DeletePlaceDialog, EditPlaceDialog, EditRegionDialog } from './WorldEditors'

type RegionNode = WorldMap['regions'][number]

interface RegionViewProps {
  campaignId: string
  regionId: string | null
  regionName: (id: string) => string
  /** Every region with its parent (world map), for the path and the regions within. */
  regions: readonly RegionNode[]
  /** FP-074: editing and deleting places and regions; ways can always be added and removed. */
  gameMaster: boolean
  language: string
  onTravel: (place: { id: string; name: string }) => void
  onOpenRegion: (regionId: string) => void
}

/** Parents of a region, outermost first (FP-061). */
function pathOf(regions: readonly RegionNode[], id: string): RegionNode[] {
  const path: RegionNode[] = []
  let parent = regions.find((r) => r.id === id)?.parent_region_id
  while (parent && !path.some((r) => r.id === parent)) {
    const region = regions.find((r) => r.id === parent)
    if (!region) break
    path.unshift(region)
    parent = region.parent_region_id
  }
  return path
}

/** FP-066, FP-146: a region as graph (Cytoscape) and as an equivalent list of places and their ways. */
export function RegionView({ campaignId, regionId, regionName, regions, gameMaster, language, onTravel, onOpenRegion }: RegionViewProps) {
  const { t, i18n } = useTranslation()
  const map = useRegionMap(campaignId, regionId)
  const favorite = useSetFavorite(campaignId)
  const removeExit = useRemoveExit(campaignId)
  const [way, setWay] = useState<{ from: string; to?: string } | null>(null)
  const data = map.data
  const graph = useMemo(
    () =>
      data && {
        nodes: data.nodes.map(
          (n): GraphNode => ({ id: n.id, label: n.name, kind: n.here ? 'here' : n.favorite ? 'favorite' : n.stub ? 'unexplored' : 'visited' }),
        ),
        edges: onePerPair(data.edges.map((e) => ({ id: e.exit_id, source: e.from_id, target: e.to_id }))),
      },
    [data],
  )
  if (map.isPending) return <Skeleton lines={6} />
  if (map.isError) return <ErrorState error={map.error} onRetry={() => void map.refetch()} />
  if (!data || !graph) return null
  const name = regionName(data.region_id)
  const nameOf = (id: string) => data.nodes.find((n) => n.id === id)?.name ?? id
  const focusPlace = (id: string) => document.getElementById(`place-${id}`)?.focus()
  const path = pathOf(regions, data.region_id)
  const within = regions.filter((r) => r.parent_region_id === data.region_id)
  const inside = data.nodes.filter((n) => n.region_id === data.region_id)
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          {path.length > 0 && (
            <nav aria-label={t('map.edit.path')}>
              <ol className="flex flex-wrap gap-1 text-sm text-text-muted">
                {path.map((region) => (
                  <li key={region.id} lang={language}>
                    <button
                      type="button"
                      className="min-h-11 underline decoration-dotted underline-offset-4 hover:text-accent-action"
                      aria-label={t('map.showRegionOf', { name: region.name })}
                      onClick={() => onOpenRegion(region.id)}
                    >
                      {region.name}
                    </button>
                    <span aria-hidden="true"> ›</span>
                  </li>
                ))}
              </ol>
            </nav>
          )}
          <h2 lang={language} className="text-2xl">
            {name}
          </h2>
        </div>
        {gameMaster && (
          <EditRegionDialog
            campaignId={campaignId}
            id={data.region_id}
            name={name}
            language={language}
            regions={regions.filter((r) => r.id !== data.region_id && !r.pending)}
          />
        )}
      </div>
      {within.length > 0 && (
        <section aria-label={t('map.edit.withinOf', { name })} className="flex flex-col gap-2">
          <h3 className="font-semibold">{t('map.edit.withinOf', { name })}</h3>
          <ul className="flex flex-wrap gap-2">
            {within.map((region) => (
              <li key={region.id} lang={language} className="flex min-h-11 items-center gap-2 rounded-md border border-border-subtle px-3">
                {region.name}
                {region.pending ? (
                  <Badge tone="info">{t('map.pending')}</Badge>
                ) : (
                  <Button variant="ghost" aria-label={t('map.showRegionOf', { name: region.name })} onClick={() => onOpenRegion(region.id)}>
                    {t('map.showRegion')}
                  </Button>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}
      <Graph
        nodes={graph.nodes}
        edges={graph.edges}
        onSelect={focusPlace}
        actions={(id) => {
          const place = data.nodes.find((n) => n.id === id)
          if (!place) return []
          return [
            ...(place.visited && !place.here ? [{ label: t('map.travelTo', { name: place.name }), onSelect: () => onTravel({ id, name: place.name }) }] : []),
            ...(!place.stub
              ? [{ label: place.favorite ? t('map.unfavoriteOf', { name: place.name }) : t('map.favoriteOf', { name: place.name }), onSelect: () => favorite.mutate({ locationId: id, favorite: !place.favorite }) }]
              : []),
            ...(place.region_id === data.region_id ? [{ label: t('map.edit.addWayFrom', { name: place.name }), onSelect: () => setWay({ from: id }) }] : []),
          ]
        }}
        onConnect={(from, to) => {
          const ends = [from, to].map((id) => data.nodes.find((n) => n.id === id))
          if (ends.every((n) => n?.region_id === data.region_id)) setWay({ from, to })
        }}
      />
      {way && (
        <WayDialog
          key={`${way.from}-${way.to ?? ''}`}
          campaignId={campaignId}
          from={{ id: way.from, name: nameOf(way.from) }}
          places={inside.filter((other) => other.id !== way.from)}
          language={language}
          control={{ to: way.to, onClose: () => setWay(null) }}
        />
      )}
      <p className="text-sm text-text-muted">{t('map.listHint')} {t('map.graphHint')}</p>
      {favorite.isError && <RefusalError error={favorite.error} prefix="map.refused" />}
      {removeExit.isError && <RefusalError error={removeExit.error} prefix="map.refused" />}
      <ul aria-label={t('map.places', { region: name })} className="grid gap-3 md:grid-cols-2">
        {data.nodes.map((place) => {
          const ways = data.edges.filter((e) => e.from_id === place.id)
          return (
            <PlaceItem
              key={place.id}
              place={place}
              language={language}
              onTravel={() => onTravel({ id: place.id, name: place.name })}
              onFavorite={(next) => !favorite.isPending && favorite.mutate({ locationId: place.id, favorite: next })}
            >
              {ways.length > 0 && (
                <ul aria-label={t('map.ways', { name: place.name })} className="text-sm text-text-muted">
                  {ways.map((way) => (
                    <li key={way.exit_id} lang={language} className="flex flex-wrap items-center justify-between gap-x-2">
                      {t(way.leaves_region ? 'map.wayOut' : 'map.way', { name: nameOf(way.to_id), duration: shortMinutes(way.travel_minutes, i18n.language) })}
                      <Button
                        variant="ghost"
                        aria-label={t('map.edit.removeWay', { from: place.name, to: nameOf(way.to_id) })}
                        onClick={() => !removeExit.isPending && removeExit.mutate(way.exit_id)}
                      >
                        {t('map.edit.remove')}
                      </Button>
                    </li>
                  ))}
                </ul>
              )}
              {place.region_id === data.region_id && (
                <div className="flex flex-wrap gap-2">
                  <WayDialog
                    campaignId={campaignId}
                    from={{ id: place.id, name: place.name }}
                    places={inside.filter((other) => other.id !== place.id)}
                    language={language}
                  />
                  {gameMaster && <EditPlaceDialog campaignId={campaignId} id={place.id} name={place.name} language={language} />}
                  {gameMaster && !place.here && <DeletePlaceDialog campaignId={campaignId} id={place.id} name={place.name} />}
                </div>
              )}
            </PlaceItem>
          )
        })}
      </ul>
    </div>
  )
}
