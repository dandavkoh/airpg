import { useMutation, useQuery } from '@tanstack/react-query'
import { apiRequest } from '../client'
import type { components } from '../schema'
import { useInvalidateCampaignState } from './adventure'

export type RegionMap = components['schemas']['RegionMap']
export type WorldMap = components['schemas']['WorldMap']
export type Route = components['schemas']['Route']

const path = (id: string) => `/campaigns/${encodeURIComponent(id)}`

export const mapKeys = {
  // under the campaign's `state` key, so a turn or a move refreshes them too
  region: (id: string, regionId: string | null) => ['campaigns', id, 'state', 'map', 'region', regionId ?? 'here'] as const,
  world: (id: string) => ['campaigns', id, 'state', 'map', 'world'] as const,
  route: (id: string, destination: string) => ['campaigns', id, 'state', 'map', 'route', destination] as const,
}

/** FP-066: places and exits of a region; `null` is the player's region. */
export const useRegionMap = (id: string, regionId: string | null) =>
  useQuery({
    queryKey: mapKeys.region(id, regionId),
    queryFn: ({ signal }) =>
      apiRequest<RegionMap>(`${path(id)}/map/region${regionId ? `?region_id=${encodeURIComponent(regionId)}` : ''}`, { signal }),
  })

/** FP-066: regions and how they connect. */
export const useWorldMap = (id: string) =>
  useQuery({ queryKey: mapKeys.world(id), queryFn: ({ signal }) => apiRequest<WorldMap>(`${path(id)}/map/world`, { signal }) })

/** FP-065: the shortest known route and its time; nothing changes. Refusals are 422 with a rule code. */
export const useTravelPreview = (id: string, destination: string | null) =>
  useQuery({
    queryKey: mapKeys.route(id, destination ?? ''),
    queryFn: ({ signal }) =>
      apiRequest<Route>(`${path(id)}/fast-travel/preview?destination_id=${encodeURIComponent(destination ?? '')}`, { signal }),
    enabled: destination !== null,
    retry: false,
  })

/** FP-065 (BUG-08): checked on the server; the route's time passes, the party comes along. */
export function useFastTravel(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: (destination: string) =>
      apiRequest(`${path(id)}/fast-travel`, { method: 'POST', body: { destination_id: destination, companion_ids: [] } }),
    onSuccess: () => invalidate(),
  })
}

/** FP-067: marks or unmarks a favorite place. */
export function useSetFavorite(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: ({ locationId, favorite }: { locationId: string; favorite: boolean }) =>
      apiRequest(`${path(id)}/locations/${encodeURIComponent(locationId)}/favorite`, { method: 'PUT', body: { favorite } }),
    onSuccess: () => invalidate(),
  })
}

export type NewExit = components['schemas']['NewExitRequest']
export type LocationPatch = components['schemas']['LocationPatch']
export type RegionPatch = components['schemas']['RegionPatch']
type Location = components['schemas']['Location']
type RegionView = components['schemas']['RegionView']

/** A place's full record, e.g. to prefill the editor. */
export const useLocation = (id: string, locationId: string | null) =>
  useQuery({
    queryKey: ['campaigns', id, 'state', 'location', locationId ?? ''],
    queryFn: ({ signal }) => apiRequest<Location>(`${path(id)}/locations/${encodeURIComponent(locationId ?? '')}`, { signal }),
    enabled: locationId !== null,
  })

/** A region's full record with its places. */
export const useRegion = (id: string, regionId: string | null) =>
  useQuery({
    queryKey: ['campaigns', id, 'state', 'region', regionId ?? ''],
    queryFn: ({ signal }) => apiRequest<RegionView>(`${path(id)}/regions/${encodeURIComponent(regionId ?? '')}`, { signal }),
    enabled: regionId !== null,
  })

/** FP-063: a way to a known place, or to a new one (a room here, a region within) generated on entry. */
export function useAddExit(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: (exit: NewExit) => apiRequest(`${path(id)}/exits`, { method: 'POST', body: exit }),
    onSuccess: () => invalidate(),
  })
}

/** FP-063: a two-way exit goes with its way back. */
export function useRemoveExit(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: (exitId: string) => apiRequest(`${path(id)}/exits/${encodeURIComponent(exitId)}`, { method: 'DELETE' }),
    onSuccess: () => invalidate(),
  })
}

/** FP-074 (game master mode): only the fields sent change. */
export function useEditLocation(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: ({ locationId, patch }: { locationId: string; patch: LocationPatch }) =>
      apiRequest<Location>(`${path(id)}/locations/${encodeURIComponent(locationId)}`, { method: 'PUT', body: patch }),
    onSuccess: () => invalidate(),
  })
}

/** FP-074 (game master mode): with its exits and the things lying there; refused where anyone is. */
export function useDeleteLocation(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: (locationId: string) => apiRequest(`${path(id)}/locations/${encodeURIComponent(locationId)}`, { method: 'DELETE' }),
    onSuccess: () => invalidate(),
  })
}

/** FP-074 (game master mode): name, texts, the region it lies in. */
export function useEditRegion(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: ({ regionId, patch }: { regionId: string; patch: RegionPatch }) =>
      apiRequest(`${path(id)}/regions/${encodeURIComponent(regionId)}`, { method: 'PUT', body: patch }),
    onSuccess: () => invalidate(),
  })
}
