import { useSearchParams } from 'react-router'
import { ContainerDialog } from '../features/items/ContainerDialog'
import { CraftingDialog } from '../features/items/CraftingDialog'
import { TradeDialog } from '../features/items/TradeDialog'
import { ItemDetailsDialog } from '../features/items/ItemDetailsDialog'
import { WorkbenchDialog } from '../features/items/WorkbenchDialog'
import { asCraftMode, CONTAINER_PARAM, CRAFT_PARAM, STATION_PARAM, TARGET_PARAM, TRADE_PARAM, withItemDetails, withItemDialog, WORKBENCH_PARAM, DETAILS_PARAM } from '../lib/itemDialogs'

interface ItemDialogsProps {
  campaignId: string
  playerId: string | undefined
  /** Narration language of the campaign, for `lang` on its texts. */
  language: string
}

/** FP-155, FP-180, FP-157: container, crafting, trade, module and item detail dialogs over whichever campaign view opened them (`lib/itemDialogs.ts`). */
export function ItemDialogs({ campaignId, playerId, language }: ItemDialogsProps) {
  const [params, setParams] = useSearchParams()
  const close = () => setParams((current) => withItemDialog(current), { replace: true })
  const container = params.get(CONTAINER_PARAM)
  const craft = asCraftMode(params.get(CRAFT_PARAM))
  const trade = params.get(TRADE_PARAM)
  const workbench = params.get(WORKBENCH_PARAM)
  const details = params.get(DETAILS_PARAM)
  return (
    <>
      {container && playerId && (
        <ContainerDialog key={container} campaignId={campaignId} thingId={container} playerId={playerId} language={language} onClose={close} />
      )}
      {craft && (
        <CraftingDialog
          key={craft}
          campaignId={campaignId}
          mode={craft}
          station={params.get(STATION_PARAM)}
          target={params.get(TARGET_PARAM)}
          language={language}
          onClose={close}
        />
      )}
      {trade && <TradeDialog key={trade} campaignId={campaignId} npcId={trade} language={language} onClose={close} />}
      {workbench && <WorkbenchDialog key={workbench} campaignId={campaignId} baseId={workbench} language={language} onClose={close} />}
      {details && <ItemDetailsDialog key={details} campaignId={campaignId} thingId={details} language={language} onClose={() => setParams((current) => withItemDetails(current, null), { replace: true })} />}
    </>
  )
}
