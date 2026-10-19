import { useTranslation } from 'react-i18next'
import { Link, useParams, useSearchParams } from 'react-router'
import { useScene } from '../../api/queries/adventure'
import { useAdminNpcs } from '../../api/queries/gameMaster'
import { useRegionMap } from '../../api/queries/map'
import { useGameMaster } from '../../api/queries/rules'
import { GmBadge } from '../../design/game/GmBadge'
import { Badge } from '../../design/primitives/Badge'
import { Button, buttonClass } from '../../design/primitives/Button'
import { EmptyState } from '../../design/primitives/EmptyState'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Panel } from '../../design/primitives/Panel'
import { Skeleton } from '../../design/primitives/Skeleton'
import { NpcEditDialog } from './NpcEditDialog'
import { ToolForm } from './ToolForm'

const NPC_PARAM = 'npc'

/**
 * Route `/campaigns/:campaignId/game-master` (FP-162, FP-161 `/list_npcs` and `/locate`, FP-050): the game
 * master's tools, every NPC with its place, and NPC editing. Without the mode the page only says how to
 * switch it on; the backend refuses every tool anyway (403). `?npc=<id>` opens the editor.
 */
export function GameMasterPage() {
  const { campaignId = '' } = useParams()
  const { t } = useTranslation()
  const gameMaster = useGameMaster(campaignId)
  const rules = `/campaigns/${encodeURIComponent(campaignId)}/rules`
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-3xl">{t('gm.title')}</h1>
        <GmBadge />
      </div>
      {gameMaster ? (
        <Tools campaignId={campaignId} />
      ) : (
        <EmptyState
          title={t('gm.off')}
          description={t('gm.offHint')}
          action={
            <Link to={rules} className={buttonClass('secondary')}>
              {t('gm.toRules')}
            </Link>
          }
        />
      )}
    </div>
  )
}

function Tools({ campaignId }: { campaignId: string }) {
  const { t } = useTranslation()
  const [params, setParams] = useSearchParams()
  const scene = useScene(campaignId).data
  const npcs = useAdminNpcs(campaignId, true)
  const places = useRegionMap(campaignId, null).data?.nodes ?? []
  const language = scene?.language ?? 'en'
  const people = [...(scene ? [scene.player] : []), ...(npcs.data ?? [])]
  const nameOf = (id: string) => people.find((p) => p.id === id)?.name ?? id
  const placeOf = (id: string | null | undefined) => (id ? (places.find((p) => p.id === id)?.name ?? id) : t('gm.npcs.nowhere'))
  const editing = params.get(NPC_PARAM)
  return (
    <>
      <p className="max-w-prose text-text-muted">{t('gm.intro')}</p>
      <ToolForm campaignId={campaignId} people={people} places={places} needs={scene?.needs ?? []} language={language} />
      <Panel heading={t('gm.npcs.title')}>
        {npcs.isPending && <Skeleton lines={4} />}
        {npcs.isError && <ErrorState error={npcs.error} onRetry={() => void npcs.refetch()} />}
        {npcs.data && npcs.data.length === 0 && <p className="text-text-muted">{t('gm.npcs.none')}</p>}
        {npcs.data && npcs.data.length > 0 && (
          <ul aria-label={t('gm.npcs.title')} className="grid gap-3 md:grid-cols-2">
            {npcs.data.map((npc) => (
              <li key={npc.id} aria-label={npc.name} className="flex flex-col gap-2 rounded-md border border-border-subtle p-3 font-ui">
                <div className="flex flex-wrap items-center gap-2">
                  <span lang={language} className="font-semibold">
                    {npc.name}
                  </span>
                  {npc.is_dead && <Badge tone="danger">{t('gm.npcs.dead')}</Badge>}
                  {npc.hidden_from_player && <Badge tone="warning">{t('gm.npcs.hidden')}</Badge>}
                </div>
                <p lang={language} className="text-sm">
                  {t('gm.npcs.at', { place: placeOf(npc.location_id) })}
                </p>
                <div className="flex flex-wrap gap-2">
                  <Button variant="secondary" aria-label={t('gm.npcs.editOf', { name: npc.name })} onClick={() => setParams({ [NPC_PARAM]: npc.id })}>
                    {t('gm.npcs.edit')}
                  </Button>
                  <Link
                    to={`/campaigns/${encodeURIComponent(campaignId)}/characters/${encodeURIComponent(npc.id)}`}
                    aria-label={t('party.sheetOf', { name: npc.name })}
                    className={buttonClass('ghost')}
                  >
                    {t('party.sheet')}
                  </Link>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Panel>
      {editing && (
        <NpcEditDialog key={editing} campaignId={campaignId} actorId={editing} language={language} nameOf={nameOf} onClose={() => setParams({}, { replace: true })} />
      )}
    </>
  )
}
