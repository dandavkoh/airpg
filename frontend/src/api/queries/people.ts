import { useMutation, useQuery } from '@tanstack/react-query'
import { apiRequest } from '../client'
import type { components } from '../schema'
import { useInvalidateCampaignState } from './adventure'

export type Actor = components['schemas']['Actor']
export type Faction = components['schemas']['Faction']
export type Standing = components['schemas']['Standing']
export type CharacterSheet = components['schemas']['CharacterSheet']

export const peopleKeys = {
  // under the campaign's `state` key, so a turn or a move refreshes them too
  party: (id: string) => ['campaigns', id, 'state', 'party'] as const,
  factions: (id: string) => ['campaigns', id, 'state', 'factions'] as const,
  standings: (id: string) => ['campaigns', id, 'state', 'standings'] as const,
  sheet: (id: string, actorId: string) => ['campaigns', id, 'state', 'actors', actorId, 'sheet'] as const,
}

const path = (id: string) => `/campaigns/${encodeURIComponent(id)}`

/** FP-142: who travels with the player. */
export const useParty = (id: string) =>
  useQuery({ queryKey: peopleKeys.party(id), queryFn: ({ signal }) => apiRequest<Actor[]>(`${path(id)}/party`, { signal }) })

/** FP-041: an NPC at the player's place joins (`member`) or leaves the party; the backend checks it (422). */
export function useSetPartyMember(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: ({ actorId, member }: { actorId: string; member: boolean }) =>
      member
        ? apiRequest<Actor[]>(`${path(id)}/party`, { method: 'POST', body: { actor_id: actorId } })
        : apiRequest<Actor[]>(`${path(id)}/party/${encodeURIComponent(actorId)}`, { method: 'DELETE' }),
    onSuccess: () => invalidate(),
  })
}

/** FP-144: the campaign's factions. */
export const useFactions = (id: string) =>
  useQuery({
    queryKey: peopleKeys.factions(id),
    queryFn: ({ signal }) => apiRequest<Faction[]>(`${path(id)}/factions`, { signal }),
  })

/** FP-046: the player's standing per faction with the tier it reaches, derived on the server. */
export const useStandings = (id: string) =>
  useQuery({
    queryKey: peopleKeys.standings(id),
    queryFn: ({ signal }) => apiRequest<Standing[]>(`${path(id)}/player/standings`, { signal }),
  })

/** FP-092: create (`isNew`) or replace a faction; relations must name existing factions (422). */
export function useSaveFaction(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: ({ faction, isNew }: { faction: Faction; isNew: boolean }) =>
      isNew
        ? apiRequest<Faction>(`${path(id)}/factions`, { method: 'POST', body: faction })
        : apiRequest<Faction>(`${path(id)}/factions/${encodeURIComponent(faction.id)}`, { method: 'PUT', body: faction }),
    onSuccess: () => invalidate(),
  })
}

/** Refused (422) while characters, places, standings or relations refer to the faction. */
export function useDeleteFaction(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: (factionId: string) =>
      apiRequest<undefined>(`${path(id)}/factions/${encodeURIComponent(factionId)}`, { method: 'DELETE' }),
    onSuccess: () => invalidate(),
  })
}

/** FP-046: sets the player's standing with one faction (−1000…1000, checked by the backend). */
export function useSetStanding(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: ({ factionId, value }: { factionId: string; value: number }) =>
      apiRequest<Actor>(`${path(id)}/player/factions/${encodeURIComponent(factionId)}/standing`, {
        method: 'PUT',
        body: { value },
      }),
    onSuccess: () => invalidate(),
  })
}

/** FP-142 (legacy NPC view): any visible character's sheet, with the same derived values as the player's. */
export const useActorSheet = (id: string, actorId: string) =>
  useQuery({
    queryKey: peopleKeys.sheet(id, actorId),
    queryFn: ({ signal }) =>
      apiRequest<CharacterSheet>(`${path(id)}/actors/${encodeURIComponent(actorId)}/sheet`, { signal }),
  })
