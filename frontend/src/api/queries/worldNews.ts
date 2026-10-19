import { useQuery } from '@tanstack/react-query'
import { apiRequest } from '../client'
import type { components } from '../schema'

export type WorldNews = components['schemas']['WorldNews']

/** NF-14, FP-028: what the player knows of the living world; refreshed with every turn or move. */
export const useWorldNews = (id: string) =>
  useQuery({
    // under the campaign's `state` key, so a turn or a move refreshes it too
    queryKey: ['campaigns', id, 'state', 'world-news'] as const,
    queryFn: ({ signal }) => apiRequest<WorldNews>(`/campaigns/${encodeURIComponent(id)}/world-news`, { signal }),
  })
