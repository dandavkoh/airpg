import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback } from 'react'
import { apiRequest } from '../client'
import type { components } from '../schema'
import type { TurnRecord } from '../sse'
import { campaignKeys } from './campaigns'

export type SceneView = components['schemas']['SceneView']
export type HistoryEntry = components['schemas']['HistoryEntry']
export type CalendarView = components['schemas']['CalendarView']
export type Location = components['schemas']['Location']
export type Quest = components['schemas']['Quest']

/** Entries the story log loads; the backend allows up to 500. */
export const HISTORY_LIMIT = 200
/** Turns whose roll cards the story log can show; the backend allows up to 200. */
export const TURN_LIMIT = 50

export const adventureKeys = {
  /** Everything a turn or a move may change; invalidated as a whole afterwards. */
  state: (id: string) => ['campaigns', id, 'state'] as const,
  scene: (id: string) => ['campaigns', id, 'state', 'scene'] as const,
  history: (id: string) => ['campaigns', id, 'state', 'history'] as const,
  turns: (id: string) => ['campaigns', id, 'state', 'turns'] as const,
  calendar: (id: string) => ['campaigns', id, 'state', 'calendar'] as const,
  questOffers: (id: string) => ['campaigns', id, 'state', 'quest-offers'] as const,
  quests: (id: string) => ['campaigns', id, 'state', 'quests'] as const,
  location: (id: string, locationId: string) => ['campaigns', id, 'locations', locationId] as const,
}

const path = (id: string) => `/campaigns/${encodeURIComponent(id)}`

export const useScene = (id: string) =>
  useQuery({
    queryKey: adventureKeys.scene(id),
    queryFn: ({ signal }) => apiRequest<SceneView>(`${path(id)}/scene`, { signal }),
  })

export const useHistory = (id: string) =>
  useQuery({
    queryKey: adventureKeys.history(id),
    queryFn: ({ signal }) => apiRequest<HistoryEntry[]>(`${path(id)}/history?limit=${HISTORY_LIMIT}`, { signal }),
  })

/** Finished turns for the roll cards and changes of entries from before the page opened (FP-140). */
export const useRecentTurns = (id: string) =>
  useQuery({
    queryKey: adventureKeys.turns(id),
    queryFn: ({ signal }) => apiRequest<TurnRecord[]>(`${path(id)}/turns?limit=${TURN_LIMIT}`, { signal }),
  })

/** Month and weekday names are world data in the campaign language (architecture §7.6). */
export const useCalendar = (id: string) =>
  useQuery({
    queryKey: adventureKeys.calendar(id),
    queryFn: ({ signal }) => apiRequest<CalendarView>(`${path(id)}/calendar`, { signal }),
  })

/** For `move` history entries, which carry only the location id. */
export const useLocation = (id: string, locationId: string) =>
  useQuery({
    queryKey: adventureKeys.location(id, locationId),
    queryFn: ({ signal }) =>
      apiRequest<Location>(`${path(id)}/locations/${encodeURIComponent(locationId)}`, { signal }),
    staleTime: Infinity, // a past destination's name does not change during a session
  })

export const useQuestOffers = (id: string, enabled: boolean) =>
  useQuery({
    queryKey: adventureKeys.questOffers(id),
    queryFn: ({ signal }) => apiRequest<Quest[]>(`${path(id)}/quest-offers`, { signal }),
    enabled,
  })

/** FP-090: the player's quest journal. */
export const useQuests = (id: string) =>
  useQuery({
    queryKey: adventureKeys.quests(id),
    queryFn: ({ signal }) => apiRequest<Quest[]>(`${path(id)}/quests`, { signal }),
  })

/** After a turn or a move: scene, history, calendar, offers, and the campaign entry (turn count). */
export function useInvalidateCampaignState(id: string) {
  const client = useQueryClient()
  return useCallback(
    () =>
      Promise.all([
        client.invalidateQueries({ queryKey: adventureKeys.state(id) }),
        client.invalidateQueries({ queryKey: campaignKeys.detail(id), exact: true }),
        client.invalidateQueries({ queryKey: campaignKeys.all, exact: true }),
      ]),
    [client, id],
  )
}

export interface Move {
  exitId: string
  /** Follow the generation of unexplored land with `followProgress` (TI-14). */
  progressId: string
  /** Aborting closes the request; the backend then cancels the generation and nothing changes. */
  signal: AbortSignal
}

/** FP-064: only through an exit of the current location; the backend answers with the new scene. */
export function useMove(id: string) {
  const client = useQueryClient()
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: ({ exitId, progressId, signal }: Move) =>
      apiRequest<SceneView>(`${path(id)}/move?progress_id=${encodeURIComponent(progressId)}`, {
        method: 'POST',
        body: { exit_id: exitId },
        signal,
      }),
    onSuccess: (scene) => {
      client.setQueryData(adventureKeys.scene(id), scene)
      return invalidate()
    },
  })
}

/** FP-042: pick a thing up from the scene into an actor's inventory; the answer is the new scene. */
export function usePickUp(id: string) {
  const client = useQueryClient()
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: ({ thingId, actorId, count }: { thingId: string; actorId: string; count: number }) =>
      apiRequest<SceneView>(`${path(id)}/things/${encodeURIComponent(thingId)}/move`, {
        method: 'POST',
        body: { target: { kind: 'actor', id: actorId }, count },
      }),
    onSuccess: (scene) => {
      client.setQueryData(adventureKeys.scene(id), scene)
      return invalidate()
    },
  })
}

export function useAnswerQuestOffer(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: ({ questId, accept }: { questId: string; accept: boolean }) =>
      apiRequest<Quest[]>(`${path(id)}/quest-offers/${encodeURIComponent(questId)}`, {
        method: 'POST',
        body: { accept },
      }),
    onSuccess: () => invalidate(),
  })
}

export const startTurn = (id: string, clientTurnId: string, text: string) =>
  apiRequest<TurnRecord>(`${path(id)}/turns`, { method: 'POST', body: { client_turn_id: clientTurnId, text } })

export const cancelTurn = (id: string, turnId: string) =>
  apiRequest<TurnRecord>(`${path(id)}/turns/${encodeURIComponent(turnId)}/cancel`, { method: 'POST' })

export const answerTurn = (id: string, turnId: string, value: string) =>
  apiRequest<TurnRecord>(`${path(id)}/turns/${encodeURIComponent(turnId)}/input`, {
    method: 'POST',
    body: { value },
  })

/** FP-070: replaces the calendar of a running campaign (game master mode, else 403); dates keep their place in time. */
export function useReplaceCalendar(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: (calendar: components['schemas']['Calendar']) =>
      apiRequest<CalendarView>(`${path(id)}/calendar`, { method: 'PUT', body: calendar }),
    onSuccess: () => invalidate(),
  })
}

/** FP-015: exactly three suggested actions from one AI call; nothing changes. */
export const useActionSuggestions = (id: string) =>
  useMutation({
    mutationFn: () =>
      apiRequest<components['schemas']['Suggestions']>(`${path(id)}/action-suggestions`, { method: 'POST' }),
  })

const questPath = (id: string, questId: string) => `${path(id)}/quests/${encodeURIComponent(questId)}`

/** FP-143: pause or resume a quest. */
export function usePauseQuest(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: ({ questId, paused }: { questId: string; paused: boolean }) =>
      apiRequest<Quest>(`${questPath(id, questId)}/paused`, { method: 'PUT', body: { paused } }),
    onSuccess: () => invalidate(),
  })
}

/** FP-143: the player gives a quest up; it leaves the journal. */
export function useAbandonQuest(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: (questId: string) => apiRequest<undefined>(questPath(id, questId), { method: 'DELETE' }),
    onSuccess: () => invalidate(),
  })
}

/** FP-143 (legacy quest editor): an objective done by hand; the last required one gives the rewards once. */
export function useCompleteObjective(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: ({ questId, objectiveId }: { questId: string; objectiveId: string }) =>
      apiRequest<Quest>(`${questPath(id, questId)}/objectives/${encodeURIComponent(objectiveId)}/complete`, { method: 'POST' }),
    onSuccess: () => invalidate(),
  })
}

/** FP-143: the whole quest replaced (game master mode, else 403). */
export function useEditQuest(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: (quest: Quest) => apiRequest<Quest>(questPath(id, quest.id), { method: 'PUT', body: quest }),
    onSuccess: () => invalidate(),
  })
}

export type TrackerChange = components['schemas']['TrackerChange']

/** FP-053: the same checked change the story proposes (add, update, remove; typed per kind). */
export function useChangeTracker(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: (change: TrackerChange) => apiRequest(`${path(id)}/trackers`, { method: 'POST', body: change }),
    onSuccess: () => invalidate(),
  })
}
