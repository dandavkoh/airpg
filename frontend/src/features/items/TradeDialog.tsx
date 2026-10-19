import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useScene } from '../../api/queries/adventure'
import { useCommitTrade, useConcludeTrade, useHaggle, useStartTrade, type SessionView, type TradeResult } from '../../api/queries/items'
import type { components } from '../../api/schema'
import { NumberField } from '../../design/forms/NumberField'
import { Button } from '../../design/primitives/Button'
import { Dialog } from '../../design/primitives/Dialog'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Field } from '../../design/primitives/Field'
import { Skeleton } from '../../design/primitives/Skeleton'
import { refusalCode } from '../../lib/numbers'
import { RefusalError } from '../../design/primitives/RefusalError'
import { ItemName } from '../../design/game/ItemName'
import { RarityBadge } from '../../design/game/Rarity'

type Offer = components['schemas']['Offer']

interface TradeDialogProps {
  campaignId: string
  npcId: string
  language: string
  onClose: () => void
}

/**
 * FP-084 (legacy `barterModal`): prices and stock come from the backend (one AI call), haggling is an
 * opposed roll there, and the trade settles atomically. The dialog only collects quantities; it shows
 * no totals of its own — the settlement comes back from the backend.
 */
export function TradeDialog({ campaignId, npcId, language, onClose }: TradeDialogProps) {
  const { t } = useTranslation()
  const merchant = useScene(campaignId).data?.present.find((actor) => actor.id === npcId)?.name ?? npcId
  const start = useStartTrade(campaignId)
  const haggle = useHaggle(campaignId)
  const commit = useCommitTrade(campaignId)
  const conclude = useConcludeTrade(campaignId)
  const [session, setSession] = useState<SessionView | null>(null)
  const [result, setResult] = useState<TradeResult | null>(null)
  const [selling, setSelling] = useState<Record<string, number>>({})
  const [buying, setBuying] = useState<Record<string, number>>({})
  const [offer, setOffer] = useState('')
  const started = useRef(false)

  useEffect(() => {
    // once per dialog, also under StrictMode's double effect in development
    if (started.current) return
    started.current = true
    start.mutate(npcId, { onSuccess: setSession })
  }, [start, npcId])

  const leave = () => {
    if (session && !result && !session.refused) conclude.mutate(session.session_id, { onSettled: onClose })
    else onClose()
  }
  const lines = (chosen: Record<string, number>) =>
    Object.entries(chosen)
      .filter(([, count]) => count > 0)
      .map(([thing_id, count]) => ({ thing_id, count }))
  const trade = (acceptShortfall: boolean) =>
    session &&
    !commit.isPending &&
    commit.mutate(
      { sessionId: session.session_id, playerItems: lines(selling), merchantItems: lines(buying), acceptShortfall },
      { onSuccess: setResult },
    )
  const shortfall = commit.error ? refusalCode(commit.error) === 'merchant_insufficient_funds' : false

  return (
    <Dialog
      open
      wide
      onOpenChange={(next) => !next && leave()}
      title={t('items.trade.title', { name: merchant })}
      closeLabel={t('items.trade.leave')}
    >
      <div className="flex flex-col gap-4 font-ui">
        {start.isPending && <Skeleton lines={5} />}
        {start.isError && <RefusalError error={start.error} />}
        {session && (
          <>
            <p>{t('items.trade.purses', { player: session.player_currency, merchant: session.merchant_currency, name: merchant })}</p>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <OfferList
                label={t('items.trade.youSell')}
                offers={session.buys}
                chosen={selling}
                onChange={setSelling}
                language={language}
              />
              <OfferList
                label={t('items.trade.theySell', { name: merchant })}
                offers={session.sells}
                chosen={buying}
                onChange={setBuying}
                language={language}
              />
            </div>
            {session.check && (
              <p className="text-sm">
                {t('items.trade.check', {
                  player: session.check.player_roll,
                  playerTotal: session.check.player_total,
                  merchant: session.check.merchant_roll,
                  merchantTotal: session.check.merchant_total,
                })}
              </p>
            )}
            {session.response && (
              <p lang={language} className="font-narrative">
                {session.response}
              </p>
            )}
            {session.refused ? (
              <p role="status" className="font-semibold">
                {t('items.trade.refused', { name: merchant })}
              </p>
            ) : result ? (
              <Settlement result={result} merchant={merchant} />
            ) : (
              <>
                <form
                  noValidate
                  className="flex flex-col gap-2"
                  onSubmit={(event) => {
                    event.preventDefault()
                    if (offer.trim() && !haggle.isPending)
                      haggle.mutate({ sessionId: session.session_id, offer }, { onSuccess: (next) => (setSession(next), setOffer('')) })
                  }}
                >
                  <Field label={t('items.trade.offer')} value={offer} onChange={setOffer} lang={language} />
                  <div>
                    <Button type="submit" variant="secondary" aria-disabled={haggle.isPending}>
                      {haggle.isPending ? t('items.working') : t('items.trade.haggle')}
                    </Button>
                  </div>
                </form>
                {haggle.isError && <RefusalError error={haggle.error} />}
                {shortfall ? (
                  <div role="alert" className="flex flex-col items-start gap-2">
                    <p className="font-semibold text-status-danger">{t('items.trade.shortfall', { name: merchant })}</p>
                    <Button variant="danger" onClick={() => trade(true)}>
                      {t('items.trade.acceptShortfall')}
                    </Button>
                  </div>
                ) : (
                  commit.isError && <RefusalError error={commit.error} />
                )}
                <div>
                  <Button aria-disabled={commit.isPending} onClick={() => trade(false)}>
                    {t('items.trade.commit')}
                  </Button>
                </div>
              </>
            )}
          </>
        )}
        {conclude.isError && <ErrorState error={conclude.error} />}
      </div>
    </Dialog>
  )
}

interface OfferListProps {
  label: string
  offers: Offer[]
  chosen: Record<string, number>
  onChange: (chosen: Record<string, number>) => void
  language: string
}

function OfferList({ label, offers, chosen, onChange, language }: OfferListProps) {
  const { t } = useTranslation()
  return (
    <section aria-label={label} className="flex flex-col gap-2 rounded-md border border-border-subtle p-3">
      <h3 className="font-semibold">{label}</h3>
      {offers.length === 0 ? (
        <p className="text-text-muted">{t('items.trade.nothing')}</p>
      ) : (
        <ul className="flex flex-col gap-3">
          {offers.map(({ thing, count, unit_price }) => (
            <li key={thing.id} className="flex flex-col gap-1">
              <span className="flex flex-wrap items-center gap-2">
                <ItemName id={thing.id} label={t('items.stack', { name: thing.name, count })} rarity={thing.rarity} language={language} className="font-semibold" />
                <RarityBadge rarity={thing.rarity} />
              </span>
              <span className="text-sm text-text-muted">{t('items.trade.each', { price: unit_price })}</span>
              <NumberField
                label={t('items.trade.howMany', { name: thing.name })}
                value={chosen[thing.id] ?? 0}
                onChange={(value) => onChange({ ...chosen, [thing.id]: value ?? 0 })}
              />
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function Settlement({ result, merchant }: { result: TradeResult; merchant: string }) {
  const { t } = useTranslation()
  const { player_pays: paid, merchant_pays: received, shortfall } = result.settlement
  return (
    <div role="status" className="flex flex-col gap-1 rounded-md border border-status-success p-3">
      <p className="font-semibold">{t('items.trade.done')}</p>
      {paid > 0 && <p>{t('items.trade.youPay', { amount: paid })}</p>}
      {received > 0 &&
        (shortfall > 0 ? (
          <p>{t('items.trade.theyPayShort', { name: merchant, amount: received, shortfall })}</p>
        ) : (
          <p>{t('items.trade.theyPay', { name: merchant, amount: received })}</p>
        ))}
    </div>
  )
}
