import { queryOptions, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiRequest } from '../client'
import type { components } from '../schema'

export type WorldProfileEntry = components['schemas']['WorldProfileEntry']
export type StartProfile = components['schemas']['StartProfile']
export type CharacterSpec = components['schemas']['CharacterSpec']
export type CharacterCheck = components['schemas']['CharacterCheck']
export type WorldProfile = components['schemas']['WorldProfile']
export type Calendar = components['schemas']['Calendar']
export type Faction = components['schemas']['Faction']
type WorldProfileList = components['schemas']['WorldProfileList']

export const worldProfileKeys = {
  all: ['world-profiles'] as const,
  detail: (profileId: string) => ['world-profiles', profileId] as const,
  check: (profileId: string, character: CharacterSpec) => ['world-profiles', profileId, 'check', character] as const,
}

/** Shipped (read-only) profiles first, then own ones (FP-048, NF-13). */
export const useWorldProfiles = () =>
  useQuery({
    queryKey: worldProfileKeys.all,
    queryFn: async ({ signal }) => (await apiRequest<WorldProfileList>('/world-profiles', { signal })).profiles,
  })

/** The character as the backend would create it, with free points and bounds (FP-047); a broken rule is a 422 naming its field. */
export const characterCheckOptions = (profileId: string, character: CharacterSpec) =>
  queryOptions({
    queryKey: worldProfileKeys.check(profileId, character),
    queryFn: ({ signal }) =>
      apiRequest<CharacterCheck>(`/world-profiles/${encodeURIComponent(profileId)}/character-check`, {
        method: 'POST',
        body: character,
        signal,
      }),
    staleTime: Infinity, // same profile and character, same answer
    retry: false,
  })

/** Saves a new own world profile (FP-048); shipped ids and existing ones are a 409. */
export function useCreateWorldProfile() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (profile: StartProfile) =>
      apiRequest<WorldProfileEntry>('/world-profiles', { method: 'POST', body: profile }),
    onSuccess: () => client.invalidateQueries({ queryKey: worldProfileKeys.all, exact: true }),
  })
}

const profilePath = (id: string) => `/world-profiles/${encodeURIComponent(id)}`

/** FP-150: one profile with its calendar and start time; `builtin` ones are read-only. */
export const useWorldProfile = (profileId: string, enabled = true) =>
  useQuery({
    queryKey: worldProfileKeys.detail(profileId),
    queryFn: ({ signal }) => apiRequest<WorldProfileEntry>(profilePath(profileId), { signal }),
    enabled,
  })

/** Replaces an own profile (FP-150); shipped ones are a 409. */
export function useUpdateWorldProfile() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (profile: StartProfile) =>
      apiRequest<WorldProfileEntry>(profilePath(profile.profile.id), { method: 'PUT', body: profile }),
    onSuccess: (entry) => {
      client.setQueryData(worldProfileKeys.detail(entry.profile.id), entry)
      return client.invalidateQueries({ queryKey: worldProfileKeys.all, exact: true })
    },
  })
}

/** Moves an own profile to the trash (AGENTS.md §8); shipped ones are a 409. */
export function useDeleteWorldProfile() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (profileId: string) => apiRequest<undefined>(profilePath(profileId), { method: 'DELETE' }),
    onSuccess: () => client.invalidateQueries({ queryKey: worldProfileKeys.all, exact: true }),
  })
}

/** The Gregorian calendar as a starting point (FP-070). */
export const useDefaultCalendar = () =>
  useMutation({ mutationFn: () => apiRequest<Calendar>('/world-profiles/calendar/default') })

/** One AI call: a calendar fitting the profile; nothing is stored (FP-070). */
export const useGenerateCalendar = () =>
  useMutation({
    mutationFn: (profile: WorldProfile) =>
      apiRequest<Calendar>('/world-profiles/calendar/generate', { method: 'POST', body: profile }),
  })

export type DraftSection = 'general' | 'story' | 'player' | 'factions'

/** FP-150: the profile with one section drafted by AI after the user's wishes; nothing is stored. */
export const useDraftSection = () =>
  useMutation({
    mutationFn: ({ section, profile, instructions }: { section: DraftSection; profile: WorldProfile; instructions: string }) =>
      apiRequest<WorldProfile>(`/world-profiles/generate/${section}`, { method: 'POST', body: { profile, instructions } }),
  })
