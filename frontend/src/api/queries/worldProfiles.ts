import { queryOptions, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiRequest } from '../client'
import type { components } from '../schema'

export type WorldProfileEntry = components['schemas']['WorldProfileEntry']
export type StartProfile = components['schemas']['StartProfile']
export type CharacterSpec = components['schemas']['CharacterSpec']
export type CharacterCheck = components['schemas']['CharacterCheck']
type WorldProfileList = components['schemas']['WorldProfileList']

export const worldProfileKeys = {
  all: ['world-profiles'] as const,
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
