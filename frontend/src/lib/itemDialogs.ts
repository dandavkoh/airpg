/**
 * Container, crafting and trade dialogs (FP-155) open over any campaign view through search parameters,
 * like the choice dialog (`choice.ts`): `?container=<thingId>`, `?craft=<mode>[&station=…][&target=…]`,
 * `?trade=<npcId>`, `?workbench=<baseItemId>` (FP-180), `?item=<thingId>` (details, FP-157). The campaign layout shows them; views only set the
 * parameters.
 */
export const CONTAINER_PARAM = 'container'
export const CRAFT_PARAM = 'craft'
export const STATION_PARAM = 'station'
export const TARGET_PARAM = 'target'
export const TRADE_PARAM = 'trade'
export const WORKBENCH_PARAM = 'workbench'
export const DETAILS_PARAM = 'item'

export const ITEM_PARAMS = [CONTAINER_PARAM, CRAFT_PARAM, STATION_PARAM, TARGET_PARAM, TRADE_PARAM, WORKBENCH_PARAM, DETAILS_PARAM] as const
type ItemParam = (typeof ITEM_PARAMS)[number]

export const CRAFT_MODES = ['craft', 'process', 'salvage', 'harvest'] as const
export type CraftMode = (typeof CRAFT_MODES)[number]

export const asCraftMode = (value: string | null): CraftMode | null => CRAFT_MODES.find((mode) => mode === value) ?? null

/** The current parameters with the item dialog parameters replaced by `open` (all removed when empty). */
export function withItemDialog(current: URLSearchParams, open: Partial<Record<ItemParam, string>> = {}): URLSearchParams {
  const next = new URLSearchParams(current)
  for (const key of ITEM_PARAMS) next.delete(key)
  for (const [key, value] of Object.entries(open)) if (value) next.set(key, value)
  return next
}

/** Item details open on top of any other item dialog (a trade, a container) and close alone. */
export function withItemDetails(current: URLSearchParams, thingId: string | null): URLSearchParams {
  const next = new URLSearchParams(current)
  if (thingId) next.set(DETAILS_PARAM, thingId)
  else next.delete(DETAILS_PARAM)
  return next
}
