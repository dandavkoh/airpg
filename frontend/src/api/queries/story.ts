import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiRequest } from '../client'
import type { components } from '../schema'

type Schemas = components['schemas']
export type SceneSummary = Schemas['SceneSummary']
export type StoryEvent = Schemas['ScheduledEvent']
export type MysteryView = Schemas['MysteryView']
export type PlotNotes = Schemas['PlotNotes']
export type LorebookSummary = Schemas['LorebookSummary']
export type Lorebook = Schemas['Lorebook']
export type RelationshipGraph = Schemas['RelationshipGraph']
export type ExportFormat = 'json' | 'markdown'

/** Page size of the searchable story lists; the backend allows up to 200. */
export const STORY_PAGE = 100

// under the campaign's `state` key, so a turn or a move refreshes them too
const storyKey = (id: string, ...rest: string[]) => ['campaigns', id, 'state', 'story', ...rest] as const
const lorebooksKey = (id: string) => ['campaigns', id, 'lorebooks'] as const
const path = (id: string) => `/campaigns/${encodeURIComponent(id)}`
const search = (q: string) => `?limit=${STORY_PAGE}${q ? `&q=${encodeURIComponent(q)}` : ''}`

/** FP-147, FP-093: the scene summaries, searched on the server. */
export const useSceneSummaries = (id: string, q: string) =>
  useQuery({
    queryKey: storyKey(id, 'scenes', q),
    queryFn: ({ signal }) => apiRequest<Schemas['Page_SceneSummary_']>(`${path(id)}/story/scenes${search(q)}`, { signal }),
  })

/** FP-147, FP-161 `/scheduled`: events planned for later, searched on the server. */
export const useStoryEvents = (id: string, q: string) =>
  useQuery({
    queryKey: storyKey(id, 'scheduled', q),
    queryFn: ({ signal }) => apiRequest<Schemas['Page_ScheduledEvent_']>(`${path(id)}/story/scheduled${search(q)}`, { signal }),
  })

/** FP-094: mystery threads and boxes are the narrator's secrets (game master mode, else 403). */
export const useMysteries = (id: string, q: string, enabled: boolean) =>
  useQuery({
    queryKey: storyKey(id, 'mysteries', q),
    queryFn: ({ signal }) =>
      apiRequest<MysteryView>(`${path(id)}/story/mysteries${q ? `?q=${encodeURIComponent(q)}` : ''}`, { signal }),
    enabled,
  })

/** FP-093, FP-161 `/plot_analysis`: private plot notes (game master mode, else 403). */
export const usePlot = (id: string, enabled: boolean) =>
  useQuery({
    queryKey: storyKey(id, 'plot'),
    queryFn: ({ signal }) => apiRequest<PlotNotes>(`${path(id)}/story/plot`, { signal }),
    enabled,
  })

/** FP-145: who relates to whom among the characters the player may see. */
export const useRelationships = (id: string) =>
  useQuery({
    queryKey: storyKey(id, 'relationships'),
    queryFn: ({ signal }) => apiRequest<RelationshipGraph>(`${path(id)}/relationships`, { signal }),
  })

/** FP-166: the download address; the browser saves the answer as a file. */
export const exportUrl = (id: string, format: ExportFormat) => `/api/v1${path(id)}/export?format=${format}`

/** FP-154, FP-075: the campaign's lorebooks. */
export const useLorebooks = (id: string) =>
  useQuery({ queryKey: lorebooksKey(id), queryFn: ({ signal }) => apiRequest<LorebookSummary[]>(`${path(id)}/lorebooks`, { signal }) })

export const useLorebook = (id: string, lorebookId: string | null) =>
  useQuery({
    queryKey: [...lorebooksKey(id), lorebookId] as const,
    queryFn: ({ signal }) => apiRequest<Lorebook>(`${path(id)}/lorebooks/${encodeURIComponent(lorebookId ?? '')}`, { signal }),
    enabled: lorebookId !== null,
  })

/** The file's JSON goes to the backend as it is; the backend reads the SillyTavern format (422 otherwise). */
export function useImportLorebook(id: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (book: Schemas['LorebookImport']) => apiRequest<LorebookSummary>(`${path(id)}/lorebooks`, { method: 'POST', body: book }),
    onSuccess: () => client.invalidateQueries({ queryKey: lorebooksKey(id) }),
  })
}

export function useSetLorebookEnabled(id: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ lorebookId, enabled }: { lorebookId: string; enabled: boolean }) =>
      apiRequest<LorebookSummary>(`${path(id)}/lorebooks/${encodeURIComponent(lorebookId)}/enabled`, { method: 'PUT', body: { enabled } }),
    onSuccess: () => client.invalidateQueries({ queryKey: lorebooksKey(id) }),
  })
}

export function useDeleteLorebook(id: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (lorebookId: string) => apiRequest<undefined>(`${path(id)}/lorebooks/${encodeURIComponent(lorebookId)}`, { method: 'DELETE' }),
    onSuccess: () => client.invalidateQueries({ queryKey: lorebooksKey(id) }),
  })
}
