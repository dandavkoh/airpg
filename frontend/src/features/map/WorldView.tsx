import { useId, useMemo, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { useWorldMap, type WorldMap } from '../../api/queries/map'
import { Badge } from '../../design/primitives/Badge'
import { Button } from '../../design/primitives/Button'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Skeleton } from '../../design/primitives/Skeleton'
import { Graph, type GraphNode } from '../../design/game/Graph'
import { onePerPair } from '../../lib/graph'

interface WorldViewProps {
  campaignId: string
  language: string
  onOpenRegion: (regionId: string) => void
}

type RegionNode = WorldMap['regions'][number]

/** FP-066, FP-146, FP-061: regions and their links as graph, and as a list nested by what lies within what. */
export function WorldView({ campaignId, language, onOpenRegion }: WorldViewProps) {
  const { t } = useTranslation()
  const world = useWorldMap(campaignId)
  const data = world.data
  const graph = useMemo(
    () =>
      data && {
        nodes: data.regions.map((r): GraphNode => ({ id: r.id, label: r.name, kind: r.here ? 'here' : r.pending ? 'unexplored' : 'visited' })),
        edges: onePerPair(data.links.map((l) => ({ id: `${l.from_id}>${l.to_id}`, source: l.from_id, target: l.to_id }))),
      },
    [data],
  )
  if (world.isPending) return <Skeleton lines={6} />
  if (world.isError) return <ErrorState error={world.error} onRetry={() => void world.refetch()} />
  if (!data || !graph) return null
  const nameOf = (id: string) => data.regions.find((r) => r.id === id)?.name ?? id
  const known = new Set(data.regions.map((r) => r.id))
  const tree = (region: RegionNode, seen: ReadonlySet<string>): ReactNode => {
    const within = data.regions.filter((r) => r.parent_region_id === region.id && !seen.has(r.id))
    return (
      <RegionItem
        key={region.id}
        region={region}
        leadsTo={data.links.filter((l) => l.from_id === region.id).map((l) => nameOf(l.to_id))}
        language={language}
        onOpen={() => onOpenRegion(region.id)}
      >
        {within.length > 0 && (
          <ul aria-label={t('map.edit.withinOf', { name: region.name })} className="flex flex-col gap-2 border-l-2 border-border-subtle pl-3">
            {within.map((child) => tree(child, new Set([...seen, region.id])))}
          </ul>
        )}
      </RegionItem>
    )
  }
  return (
    <div className="flex flex-col gap-4">
      <Graph nodes={graph.nodes} edges={graph.edges} onSelect={(id) => document.getElementById(`region-${id}`)?.focus()} />
      <p className="text-sm text-text-muted">{t('map.listHint')}</p>
      <ul aria-label={t('map.regions')} className="grid gap-3 md:grid-cols-2">
        {data.regions.filter((r) => !r.parent_region_id || !known.has(r.parent_region_id)).map((root) => tree(root, new Set()))}
      </ul>
    </div>
  )
}

interface RegionItemProps {
  region: { id: string; name: string; here: boolean; visited: boolean; pending: boolean }
  leadsTo: string[]
  language: string
  onOpen: () => void
  /** The regions within it. */
  children?: ReactNode
}

function RegionItem({ region, leadsTo, language, onOpen, children }: RegionItemProps) {
  const { t } = useTranslation()
  const id = useId()
  return (
    <li id={`region-${region.id}`} aria-labelledby={id} tabIndex={-1} className="flex flex-col gap-2 rounded-md border border-border-subtle p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span id={id} lang={language} className="font-semibold">
          {region.name}
        </span>
        {region.here && (
          <Badge tone="success" icon="★">
            {t('map.here')}
          </Badge>
        )}
        {region.pending && <Badge tone="info">{t('map.pending')}</Badge>}
      </div>
      {leadsTo.length > 0 && (
        <p lang={language} className="text-sm text-text-muted">
          {t('map.leadsTo', { names: leadsTo.join(', ') })}
        </p>
      )}
      {!region.pending && region.visited && (
        <div>
          <Button variant="secondary" aria-label={t('map.showRegionOf', { name: region.name })} onClick={onOpen}>
            {t('map.showRegion')}
          </Button>
        </div>
      )}
      {children}
    </li>
  )
}
