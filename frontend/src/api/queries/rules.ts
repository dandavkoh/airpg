import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiRequest } from '../client'
import type { components } from '../schema'
import { useInvalidateCampaignState } from './adventure'

export type CampaignRules = components['schemas']['CampaignRules']
type Guidance = components['schemas']['Guidance']

const rulesKey = (id: string) => ['campaigns', id, 'rules'] as const
const guidanceKey = (id: string) => ['campaigns', id, 'state', 'guidance'] as const
const path = (id: string) => `/campaigns/${encodeURIComponent(id)}`

/** FP-105, FP-151: the campaign's rules (bounds, intervals, switches; no provider or secret fields). */
export const useRules = (id: string) =>
  useQuery({ queryKey: rulesKey(id), queryFn: ({ signal }) => apiRequest<CampaignRules>(`${path(id)}/rules`, { signal }) })

/** Replaces the rules as a whole; the backend validates every field (422). */
export function useSaveRules(id: string) {
  const client = useQueryClient()
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: (rules: CampaignRules) => apiRequest<CampaignRules>(`${path(id)}/rules`, { method: 'PUT', body: rules }),
    onSuccess: (rules) => {
      client.setQueryData(rulesKey(id), rules)
      return invalidate()
    },
  })
}

/** FP-025: the player's notes for the narrator. */
export const useGuidance = (id: string) =>
  useQuery({
    queryKey: guidanceKey(id),
    queryFn: ({ signal }) => apiRequest<Guidance>(`${path(id)}/player/prompt-guidance`, { signal }),
  })

export function useSaveGuidance(id: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (text: string) => apiRequest<Guidance>(`${path(id)}/player/prompt-guidance`, { method: 'PUT', body: { text } }),
    onSuccess: (guidance) => client.setQueryData(guidanceKey(id), guidance),
  })
}

/** FP-162: the game master tools show only in this mode; the backend refuses them otherwise (403). */
export const useGameMaster = (id: string): boolean => useRules(id).data?.game_master_mode ?? false
