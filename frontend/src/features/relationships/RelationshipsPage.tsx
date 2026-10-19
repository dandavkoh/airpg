import { useMemo } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'
import { useScene } from '../../api/queries/adventure'
import { useRelationships } from '../../api/queries/story'
import { Graph, type GraphNode } from '../../design/game/Graph'
import { Picture } from '../../design/game/Picture'
import { Badge } from '../../design/primitives/Badge'
import { Button } from '../../design/primitives/Button'
import { EmptyState } from '../../design/primitives/EmptyState'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Skeleton } from '../../design/primitives/Skeleton'

/**
 * Route `/campaigns/:campaignId/relationships` (FP-145, legacy relationship graph): who relates to whom
 * among the characters the player may see, drawn as a graph and given as an equivalent list.
 */
export function RelationshipsPage() {
  const { campaignId = '' } = useParams()
  const { t } = useTranslation()
  const graph = useRelationships(campaignId)
  const language = useScene(campaignId).data?.language ?? 'en'
  const data = graph.data
  const drawn = useMemo(
    () =>
      data && {
        nodes: data.nodes.map((n): GraphNode => ({ id: n.id, label: n.name, kind: n.is_player ? 'player' : 'person' })),
        edges: data.edges.map((e) => ({ id: `${e.source}->${e.target}`, source: e.source, target: e.target, label: e.label })),
      },
    [data],
  )
  const header = (
    <>
      <h1 className="text-3xl">{t('relationships.title')}</h1>
      <p className="max-w-prose text-text-muted">{t('relationships.intro')}</p>
    </>
  )
  if (graph.isPending) return <div className="flex flex-col gap-4">{header}<Skeleton lines={6} /></div>
  if (graph.isError)
    return (
      <div className="flex flex-col gap-4">
        {header}
        <ErrorState error={graph.error} onRetry={() => void graph.refetch()} />
      </div>
    )
  if (!data || !drawn) return null
  const nameOf = (id: string) => data.nodes.find((n) => n.id === id)?.name ?? id
  return (
    <div className="flex flex-col gap-4">
      {header}
      <div>
        <Button variant="secondary" onClick={() => void graph.refetch()} aria-disabled={graph.isFetching}>
          {t('relationships.reload')}
        </Button>
      </div>
      {data.edges.length === 0 ? (
        <EmptyState title={t('relationships.none')} description={t('relationships.noneHint')} />
      ) : (
        <>
          <Graph nodes={drawn.nodes} edges={drawn.edges} directed onSelect={(id) => document.getElementById(`person-${id}`)?.focus()} />
          <p className="text-sm text-text-muted">{t('relationships.listHint')}</p>
          <ul aria-label={t('relationships.list')} className="grid gap-3 md:grid-cols-2">
            {data.nodes.map((node) => {
              const out = data.edges.filter((e) => e.source === node.id)
              const incoming = data.edges.filter((e) => e.target === node.id)
              return (
                <li key={node.id} id={`person-${node.id}`} tabIndex={-1} aria-label={node.name} className="flex gap-3 rounded-md border border-border-subtle p-3">
                  <Picture kind="actor" id={node.id} name={node.name} imageId={node.image_id} />
                  <div className="flex min-w-0 flex-col gap-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span lang={language} className="font-semibold">
                        {node.name}
                      </span>
                      {node.is_player && <Badge icon="★">{t('relationships.you')}</Badge>}
                    </div>
                    <ul aria-label={t('relationships.towards', { name: node.name })} className="text-sm">
                      {out.map((e) => (
                        <li key={e.target} lang={language}>
                          {t('relationships.edge', { to: nameOf(e.target), label: e.label })}
                        </li>
                      ))}
                    </ul>
                    {incoming.length > 0 && (
                      <ul aria-label={t('relationships.from', { name: node.name })} className="text-sm text-text-muted">
                        {incoming.map((e) => (
                          <li key={e.source} lang={language}>
                            {t('relationships.incoming', { from: nameOf(e.source), label: e.label })}
                          </li>
                        ))}
                      </ul>
                    )}
                    {!node.is_player && (
                      <Link
                        to={`/campaigns/${encodeURIComponent(campaignId)}/characters/${encodeURIComponent(node.id)}`}
                        className="min-h-11 content-center underline decoration-dotted underline-offset-4 hover:text-accent-action"
                        aria-label={t('party.sheetOf', { name: node.name })}
                      >
                        {t('party.sheet')}
                      </Link>
                    )}
                  </div>
                </li>
              )
            })}
          </ul>
        </>
      )}
    </div>
  )
}
