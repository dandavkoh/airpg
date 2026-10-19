import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useParams, useSearchParams } from 'react-router'
import { useScene } from '../../api/queries/adventure'
import { useWorldMap, type RegionMap } from '../../api/queries/map'
import { useRules } from '../../api/queries/rules'
import { Tabs } from '../../design/primitives/Tabs'
import { FavoritesView } from './FavoritesView'
import { RegionView } from './RegionView'
import { TravelDialog } from './TravelDialog'
import { WorldView } from './WorldView'

/**
 * Route `/campaigns/:campaignId/map` (FP-146, FP-148, legacy map, world map and favorites tabs): each map
 * is drawn with Cytoscape and given as an equivalent list for keyboard and screen readers.
 */
export function MapPage() {
  const { campaignId = '' } = useParams()
  const { t } = useTranslation()
  const client = useQueryClient()
  const language = useScene(campaignId).data?.language ?? 'en'
  const world = useWorldMap(campaignId)
  const gameMaster = useRules(campaignId).data?.game_master_mode ?? false
  const [region, setRegion] = useState<string | null>(null)
  // `?tab=world` opens the world map (slash command `/world_outline`)
  const [params] = useSearchParams()
  const [tab, setTab] = useState(() => (params.get('tab') === 'world' ? 'world' : 'region'))
  const openRegion = (id: string) => {
    setRegion(id)
    setTab('region')
  }
  const [destination, setDestination] = useState<{ id: string; name: string } | null>(null)
  const regionName = (id: string) => world.data?.regions.find((r) => r.id === id)?.name ?? id
  // place names for the route: every region map already loaded
  const nameOf = (id: string) =>
    client
      .getQueriesData<RegionMap>({ queryKey: ['campaigns', campaignId, 'state', 'map', 'region'] })
      .flatMap(([, data]) => data?.nodes ?? [])
      .find((n) => n.id === id)?.name ?? id
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-3xl">{t('map.title')}</h1>
      <Tabs
        label={t('map.views')}
        value={tab}
        onValueChange={setTab}
        items={[
          {
            value: 'region',
            label: t('map.region'),
            content: (
              <RegionView
                campaignId={campaignId}
                regionId={region}
                regionName={regionName}
                regions={world.data?.regions ?? []}
                gameMaster={gameMaster}
                language={language}
                onTravel={setDestination}
                onOpenRegion={openRegion}
              />
            ),
          },
          {
            value: 'world',
            label: t('map.world'),
            content: (
              <WorldView campaignId={campaignId} language={language} onOpenRegion={openRegion} />
            ),
          },
          { value: 'favorites', label: t('map.favoritesTab'), content: <FavoritesView campaignId={campaignId} language={language} onTravel={setDestination} /> },
        ]}
      />
      <TravelDialog campaignId={campaignId} destination={destination} nameOf={nameOf} language={language} onClose={() => setDestination(null)} />
    </div>
  )
}
