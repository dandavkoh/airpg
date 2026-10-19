import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { useSheet } from '../../api/queries/character'
import { useMoveThing, useOpenContainer, useThing } from '../../api/queries/items'
import { RollCard, rollOfCheck } from '../../design/game/RollCard'
import { Button } from '../../design/primitives/Button'
import { Dialog } from '../../design/primitives/Dialog'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Field } from '../../design/primitives/Field'
import { Skeleton } from '../../design/primitives/Skeleton'
import { RefusalError } from '../../design/primitives/RefusalError'
import { ItemName } from '../../design/game/ItemName'
import { RarityBadge } from '../../design/game/Rarity'

interface ContainerDialogProps {
  campaignId: string
  thingId: string
  playerId: string
  language: string
  onClose: () => void
}

/**
 * FP-082 (legacy `thingContainerModal`, `containerOpenCheckModal`): a locked container is opened by a
 * described attempt (the backend checks it); an open one shows its contents to take and the player's
 * things to put in. Every move is a backend call; nothing is computed here.
 */
export function ContainerDialog({ campaignId, thingId, playerId, language, onClose }: ContainerDialogProps) {
  const { t } = useTranslation()
  const view = useThing(campaignId, thingId)
  const sheet = useSheet(campaignId)
  const open = useOpenContainer(campaignId)
  const move = useMoveThing(campaignId)
  const [action, setAction] = useState('')
  const container = view.data?.thing
  const locked = container?.requires_check_to_open ?? false
  const unopened = (container?.content_seeds?.length ?? 0) > 0
  const tryOpen = () => !open.isPending && open.mutate({ thingId, action })
  const carried = sheet.data?.inventory.filter((line) => line.slots.length === 0 && line.thing.id !== thingId) ?? []

  let body: ReactNode
  if (view.isPending) body = <Skeleton lines={4} />
  else if (view.isError) body = <ErrorState error={view.error} onRetry={() => void view.refetch()} />
  else if (locked)
    body = (
      <div className="flex flex-col gap-3">
        <p>{t('items.container.locked')}</p>
        <Field label={t('items.container.how')} value={action} onChange={setAction} multiline lang={language} />
        <div>
          <Button aria-disabled={open.isPending} onClick={tryOpen}>
            {open.isPending ? t('items.working') : t('items.container.tryOpen')}
          </Button>
        </div>
      </div>
    )
  else if (unopened)
    body = (
      <Button aria-disabled={open.isPending} onClick={tryOpen}>
        {open.isPending ? t('items.working') : t('items.container.open')}
      </Button>
    )
  else {
    const contents = view.data.contents
    body = (
      <div className="flex flex-col gap-4">
        <section aria-label={t('items.container.inside', { name: container?.name })} className="flex flex-col gap-2">
          <h3 className="font-ui font-semibold">{t('items.container.inside', { name: container?.name })}</h3>
          {contents.length === 0 ? (
            <p className="text-text-muted">{t('items.container.empty')}</p>
          ) : (
            <ul className="flex flex-col gap-1">
              {contents.map(({ thing, count }) => (
                <Row key={thing.id} id={thing.id} label={t('items.stack', { name: thing.name, count })} rarity={thing.rarity} language={language}>
                  <Button
                    variant="ghost"
                    aria-label={t('items.container.takeOf', { name: thing.name })}
                    onClick={() => !move.isPending && move.mutate({ thingId: thing.id, target: { kind: 'actor', id: playerId }, count })}
                  >
                    {t('items.container.take')}
                  </Button>
                </Row>
              ))}
            </ul>
          )}
        </section>
        <section aria-label={t('items.container.carried')} className="flex flex-col gap-2">
          <h3 className="font-ui font-semibold">{t('items.container.carried')}</h3>
          {carried.length === 0 ? (
            <p className="text-text-muted">{t('character.inventory.empty')}</p>
          ) : (
            <ul className="flex flex-col gap-1">
              {carried.map(({ thing, count }) => (
                <Row key={thing.id} id={thing.id} label={t('items.stack', { name: thing.name, count })} rarity={thing.rarity} language={language}>
                  <Button
                    variant="ghost"
                    aria-label={t('items.container.putOf', { name: thing.name })}
                    onClick={() => !move.isPending && move.mutate({ thingId: thing.id, target: { kind: 'container', id: thingId }, count })}
                  >
                    {t('items.container.put')}
                  </Button>
                </Row>
              ))}
            </ul>
          )}
        </section>
      </div>
    )
  }

  return (
    <Dialog open onOpenChange={(next) => !next && onClose()} title={container?.name ?? t('items.container.title')} closeLabel={t('ui.close')}>
      <div className="flex flex-col gap-4 font-ui">
        {open.data && (
          <div className="flex flex-col gap-2">
            {open.data.reason && <p lang={language}>{open.data.reason}</p>}
            {open.data.roll && <RollCard roll={rollOfCheck(open.data.roll)} />}
          </div>
        )}
        {open.isError && <RefusalError error={open.error} />}
        {move.isError && <RefusalError error={move.error} />}
        {body}
      </div>
    </Dialog>
  )
}

function Row({ id, label, rarity, language, children }: { id: string; label: string; rarity?: string | null; language: string; children: ReactNode }) {
  return (
    <li className="flex min-h-11 items-center justify-between gap-2">
      <span className="flex flex-wrap items-center gap-2">
        <ItemName id={id} label={label} rarity={rarity} language={language} />
        <RarityBadge rarity={rarity} />
      </span>
      {children}
    </li>
  )
}
