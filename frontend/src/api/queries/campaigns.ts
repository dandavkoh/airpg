import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiRequest } from '../client'
import type { components } from '../schema'

export type Campaign = components['schemas']['Campaign']
export type SnapshotInfo = components['schemas']['SnapshotInfo']
export type NewCampaign = components['schemas']['NewCampaign']
export type NewCampaignResult = components['schemas']['NewCampaignResult']

export const campaignKeys = {
  all: ['campaigns'] as const,
  detail: (id: string) => ['campaigns', id] as const,
  snapshots: (id: string) => ['campaigns', id, 'snapshots'] as const,
}

const path = (id: string) => `/campaigns/${encodeURIComponent(id)}`

/** Most recently played first (NF-06). */
export const useCampaigns = () =>
  useQuery({ queryKey: campaignKeys.all, queryFn: ({ signal }) => apiRequest<Campaign[]>('/campaigns', { signal }) })

export const useCampaign = (id: string) =>
  useQuery({ queryKey: campaignKeys.detail(id), queryFn: ({ signal }) => apiRequest<Campaign>(path(id), { signal }) })

export const useSnapshots = (id: string) =>
  useQuery({
    queryKey: campaignKeys.snapshots(id),
    queryFn: ({ signal }) => apiRequest<SnapshotInfo[]>(`${path(id)}/snapshots`, { signal }),
  })

export function useRenameCampaign() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ id, name }: { id: string; name: string }) =>
      apiRequest<Campaign>(path(id), { method: 'PATCH', body: { name } }),
    onSuccess: (campaign) => {
      client.setQueryData(campaignKeys.detail(campaign.id), campaign)
      return client.invalidateQueries({ queryKey: campaignKeys.all, exact: true })
    },
  })
}

/** Moves the campaign to the trash (the backend never hard-deletes). */
export function useDeleteCampaign() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => apiRequest<undefined>(path(id), { method: 'DELETE' }),
    onSuccess: (_, id) => {
      client.removeQueries({ queryKey: campaignKeys.detail(id) })
      return client.invalidateQueries({ queryKey: campaignKeys.all, exact: true })
    },
  })
}

export function useCreateSnapshot(id: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: () => apiRequest<SnapshotInfo>(`${path(id)}/snapshots`, { method: 'POST' }),
    onSuccess: () => client.invalidateQueries({ queryKey: campaignKeys.snapshots(id) }),
  })
}

/** The backend snapshots the current state first (`pre-restore`), so a restore is reversible. */
export function useRestoreSnapshot(id: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (snapshotId: string) =>
      apiRequest<Campaign>(`${path(id)}/snapshots/${encodeURIComponent(snapshotId)}/restore`, { method: 'POST' }),
    // the whole campaign changed: list entry, detail and snapshots
    onSuccess: () => client.invalidateQueries({ queryKey: campaignKeys.all }),
  })
}

/** The snapshot moves to the trash; the game itself is unchanged. */
export function useDeleteSnapshot(id: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (snapshotId: string) =>
      apiRequest<undefined>(`${path(id)}/snapshots/${encodeURIComponent(snapshotId)}`, { method: 'DELETE' }),
    onSuccess: () => client.invalidateQueries({ queryKey: campaignKeys.snapshots(id) }),
  })
}

export interface StartCampaign {
  request: NewCampaign
  /** Follow it with `followProgress` (TI-14). */
  progressId: string
  /** Aborting closes the request; the backend then cancels the generation and stores nothing. */
  signal: AbortSignal
}

/** New game (FP-047): world, character and intro are generated; nothing is stored unless all of it succeeds. */
export function useStartCampaign() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ request, progressId, signal }: StartCampaign) =>
      apiRequest<NewCampaignResult>(`/campaigns?progress_id=${encodeURIComponent(progressId)}`, {
        method: 'POST',
        body: request,
        signal,
      }),
    onSuccess: () => client.invalidateQueries({ queryKey: campaignKeys.all, exact: true }),
  })
}
