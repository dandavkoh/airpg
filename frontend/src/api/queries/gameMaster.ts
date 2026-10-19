import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiRequest } from '../client'
import type { components } from '../schema'
import { adventureKeys, useInvalidateCampaignState } from './adventure'

type Schemas = components['schemas']
export type AdminResult = Schemas['AdminResult']
export type NpcInfo = Schemas['NpcInfo']
export type ActorPatch = Schemas['ActorPatch']

const path = (id: string) => `/campaigns/${encodeURIComponent(id)}`

/** One game master tool (FP-162) as the backend defines it; `type` names the tool. */
export type ToolBody =
  | Schemas['AwardXpTool']
  | Schemas['HealTool']
  | Schemas['KillTool']
  | Schemas['IncapacitateTool']
  | Schemas['SetLevelTool']
  | Schemas['SetNeedTool']
  | Schemas['RefillNeedsTool']
  | Schemas['TeleportTool']
  | Schemas['TeleportThingTool']
  | Schemas['TimeTool']
  | Schemas['ImportItemTool']
  | Schemas['SetLastSeenTool']
  | Schemas['RespecSkillsTool']
  | Schemas['RespecAbilitiesTool']

const runTool = (id: string, tool: ToolBody) =>
  apiRequest<AdminResult>(`${path(id)}/admin/commands`, { method: 'POST', body: tool })

/** FP-162: runs a tool; the scene comes back and every view of the campaign is refreshed. */
export function useAdminTool(id: string) {
  const client = useQueryClient()
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: (tool: ToolBody) => runTool(id, tool),
    onSuccess: (result) => {
      client.setQueryData(adventureKeys.scene(id), result.scene)
      return invalidate()
    },
  })
}

/** FP-161 `/list_npcs`, `/locate`: every NPC and where it is (game master knowledge, else 403). */
export const useAdminNpcs = (id: string, enabled: boolean) =>
  useQuery({
    queryKey: ['campaigns', id, 'state', 'admin', 'npcs'] as const,
    queryFn: ({ signal }) => apiRequest<NpcInfo[]>(`${path(id)}/admin/npcs`, { signal }),
    enabled,
  })

/** FP-050: only the fields sent change; the backend validates them (422) and needs the mode (403). */
export function useEditNpc(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: ({ actorId, patch }: { actorId: string; patch: ActorPatch }) =>
      apiRequest<Schemas['Actor']>(`${path(id)}/npcs/${encodeURIComponent(actorId)}`, { method: 'PUT', body: patch }),
    onSuccess: () => invalidate(),
  })
}

/** FP-050: one character with every field the editor shows. */
export const useActor = (id: string, actorId: string | null) =>
  useQuery({
    queryKey: ['campaigns', id, 'state', 'actors', actorId] as const,
    queryFn: ({ signal }) => apiRequest<Schemas['Actor']>(`${path(id)}/actors/${encodeURIComponent(actorId ?? '')}`, { signal }),
    enabled: actorId !== null,
  })
