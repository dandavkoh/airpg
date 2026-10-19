import { useMutation, useQuery } from '@tanstack/react-query'
import { apiRequest } from '../client'
import type { components } from '../schema'
import { useInvalidateCampaignState } from './adventure'

export type ThingView = components['schemas']['ThingView']
export type Holder = components['schemas']['Holder']
export type CraftRequest = components['schemas']['CraftRequest']
export type CraftOutcome = components['schemas']['CraftOutcome']
export type OpenResult = components['schemas']['OpenResult']
export type SessionView = components['schemas']['SessionView']
export type TradeResult = components['schemas']['TradeResult']
export type TradeLine = components['schemas']['Line']

export const itemKeys = {
  // under the campaign's `state` key, so a turn or a move refreshes them too
  thing: (id: string, thingId: string) => ['campaigns', id, 'state', 'things', thingId] as const,
  trade: (id: string, sessionId: string) => ['campaigns', id, 'state', 'trade', sessionId] as const,
}

const path = (id: string) => `/campaigns/${encodeURIComponent(id)}`
const thingPath = (id: string, thingId: string) => `${path(id)}/things/${encodeURIComponent(thingId)}`

/** A thing with its visible contents (FP-082). */
export const useThing = (id: string, thingId: string) =>
  useQuery({ queryKey: itemKeys.thing(id, thingId), queryFn: ({ signal }) => apiRequest<ThingView>(thingPath(id, thingId), { signal }) })

/** Every item action changes the campaign state; afterwards scene, sheet and things are fetched again. */
function useStateMutation<A, R>(id: string, run: (args: A) => Promise<R>) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({ mutationFn: run, onSuccess: () => invalidate() })
}

/** FP-082: a locked container needs a described attempt (one AI call); pending contents appear once. */
export const useOpenContainer = (id: string) =>
  useStateMutation(id, ({ thingId, action }: { thingId: string; action: string }) =>
    apiRequest<OpenResult>(`${thingPath(id, thingId)}/open`, { method: 'POST', body: { action } }),
  )

/** FP-081, FP-082: give, drop, pick up, put into or take out of a container — one rule set in the backend. */
export const useMoveThing = (id: string) =>
  useStateMutation(id, ({ thingId, target, count }: { thingId: string; target: Holder; count: number }) =>
    apiRequest(`${thingPath(id, thingId)}/move`, { method: 'POST', body: { target, count } }),
  )

/** FP-081: part of a stack becomes a stack of its own. */
export const useSplitStack = (id: string) =>
  useStateMutation(id, ({ thingId, count }: { thingId: string; count: number }) =>
    apiRequest(`${thingPath(id, thingId)}/split`, { method: 'POST', body: { count } }),
  )

/** FP-081: stacks of the same thing in the same place become one. */
export const useMergeStacks = (id: string) =>
  useStateMutation(id, ({ keepId, mergeIds }: { keepId: string; mergeIds: string[] }) =>
    apiRequest(`${path(id)}/things/merge`, { method: 'POST', body: { keep_id: keepId, merge_ids: mergeIds } }),
  )

/** FP-083: craft, process, salvage or harvest; two AI calls, the backend rolls and decides. */
export const useCraft = (id: string) =>
  useStateMutation(id, (request: CraftRequest) => apiRequest<CraftOutcome>(`${path(id)}/craft`, { method: 'POST', body: request }))

/** FP-084: opens a barter session; prices come from one AI call. */
export const useStartTrade = (id: string) =>
  useStateMutation(id, (npcId: string) =>
    apiRequest<SessionView>(`${path(id)}/npcs/${encodeURIComponent(npcId)}/trade`, { method: 'POST' }),
  )

const tradePath = (id: string, sessionId: string) => `${path(id)}/trade/${encodeURIComponent(sessionId)}`

/** FP-084: an opposed roll, then the merchant reprices or ends the trade. */
export const useHaggle = (id: string) =>
  useStateMutation(id, ({ sessionId, offer }: { sessionId: string; offer: string }) =>
    apiRequest<SessionView>(`${tradePath(id, sessionId)}/haggle`, { method: 'POST', body: { offer } }),
  )

interface Commit {
  sessionId: string
  playerItems: TradeLine[]
  merchantItems: TradeLine[]
  acceptShortfall: boolean
}

/** FP-084: atomic; a merchant short of currency needs `acceptShortfall` (422 `merchant_insufficient_funds`). */
export const useCommitTrade = (id: string) =>
  useStateMutation(id, ({ sessionId, playerItems, merchantItems, acceptShortfall }: Commit) =>
    apiRequest<TradeResult>(`${tradePath(id, sessionId)}/commit`, {
      method: 'POST',
      body: { player_items: playerItems, merchant_items: merchantItems, accept_shortfall: acceptShortfall },
    }),
  )

/** FP-084: ends the session without a trade. */
export const useConcludeTrade = (id: string) =>
  useStateMutation(id, (sessionId: string) => apiRequest<undefined>(`${tradePath(id, sessionId)}/conclude`, { method: 'POST' }))

/** FP-180: a loose module goes into a free slot of its type on the base item (stacks give up one piece). */
export const useInstallModule = (id: string) =>
  useStateMutation(id, ({ baseId, moduleId, slotType }: { baseId: string; moduleId: string; slotType: string }) =>
    apiRequest(`${thingPath(id, baseId)}/modules`, { method: 'POST', body: { module_id: moduleId, slot_type: slotType } }),
  )

/** FP-180: takes an installed module out again. */
export const useRemoveModule = (id: string) =>
  useStateMutation(id, ({ baseId, moduleId }: { baseId: string; moduleId: string }) =>
    apiRequest(`${thingPath(id, baseId)}/modules/${encodeURIComponent(moduleId)}`, { method: 'DELETE' }),
  )
