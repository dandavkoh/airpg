import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiRequest } from '../client'
import type { components } from '../schema'
import { useInvalidateCampaignState } from './adventure'

export type CharacterSheet = components['schemas']['CharacterSheet']
export type Selection = components['schemas']['Selection']
export type Actor = components['schemas']['Actor']

export const characterKeys = {
  // under the campaign's `state` key, so a turn or a move refreshes them too
  sheet: (id: string) => ['campaigns', id, 'state', 'sheet'] as const,
  abilities: (id: string) => ['campaigns', id, 'state', 'ability-selection'] as const,
}

const path = (id: string) => `/campaigns/${encodeURIComponent(id)}/player`

/** FP-141: every value of the sheet comes derived from the backend. */
export const useSheet = (id: string) =>
  useQuery({
    queryKey: characterKeys.sheet(id),
    queryFn: ({ signal }) => apiRequest<CharacterSheet>(`${path(id)}/sheet`, { signal }),
  })

/** FP-034: `null` when no level waits for a choice. */
export const useAbilitySelection = (id: string, enabled = true) =>
  useQuery({
    queryKey: characterKeys.abilities(id),
    queryFn: ({ signal }) => apiRequest<Selection | null>(`${path(id)}/ability-selection`, { signal }),
    enabled,
  })

/** One AI call for the pending level's options. */
export function useGenerateAbilityOptions(id: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: () => apiRequest<Selection>(`${path(id)}/ability-selection/options`, { method: 'POST' }),
    onSuccess: (selection) => client.setQueryData(characterKeys.abilities(id), selection),
  })
}

/** Resolves with the next pending selection (or `null`) once player, choice and scene are fresh. */
export function useChooseAbilities(id: string) {
  const client = useQueryClient()
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: async (choice: components['schemas']['AbilityChoice']) => {
      await apiRequest<Actor>(`${path(id)}/ability-selection`, { method: 'POST', body: choice })
      await invalidate() // refetches the selection while the dialog shows it
      const next = client.getQueryData<Selection | null>(characterKeys.abilities(id))
      return next !== undefined
        ? next
        : apiRequest<Selection | null>(`${path(id)}/ability-selection`)
    },
  })
}

/** FP-034: rewrites one known ability (name, texts, type); the scene and the sheet show it after. */
export function useEditAbility(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: (edit: components['schemas']['AbilityEdit']) =>
      apiRequest<Actor>(`${path(id)}/abilities`, { method: 'PUT', body: edit }),
    onSuccess: () => invalidate(),
  })
}

/** FP-182: rewrites one learned spell (name, texts, mana usage); its id stays. */
export function useEditSpell(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: ({ spellId, text }: { spellId: string; text: components['schemas']['SpellText'] }) =>
      apiRequest<Actor>(`${path(id)}/spells/${encodeURIComponent(spellId)}`, { method: 'PUT', body: text }),
    onSuccess: () => invalidate(),
  })
}

type Equip = components['schemas']['EquipRequest'] & { wear: boolean }

/** FP-043: the backend picks the first free slot of the item's type when `slot` is left out. */
export function useEquip(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: ({ wear, ...request }: Equip) =>
      apiRequest<Actor>(`${path(id)}/${wear ? 'equip' : 'unequip'}`, { method: 'POST', body: request }),
    onSuccess: () => invalidate(),
  })
}

/** FP-033: spends one free skill point; the backend refuses without one. */
export function useIncreaseSkill(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: (skillId: string) =>
      apiRequest<Actor>(`${path(id)}/skills/${encodeURIComponent(skillId)}/increase`, { method: 'POST' }),
    onSuccess: () => invalidate(),
  })
}

/** FP-181: an inventory item goes into (`install`) or out of its body slot; slot and capacity are checked there. */
export function useSetImplant(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: ({ itemId, install }: { itemId: string; install: boolean }) =>
      install
        ? apiRequest<Actor>(`${path(id)}/implants`, { method: 'POST', body: { item_id: itemId } })
        : apiRequest<Actor>(`${path(id)}/implants/${encodeURIComponent(itemId)}`, { method: 'DELETE' }),
    onSuccess: () => invalidate(),
  })
}

/** FP-033: spends one free attribute point; the backend refuses without one. */
export function useIncreaseAttribute(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: (attributeId: string) =>
      apiRequest<Actor>(`${path(id)}/attributes/${encodeURIComponent(attributeId)}/increase`, { method: 'POST' }),
    onSuccess: () => invalidate(),
  })
}

/** `points`: attributes and skills back to the baseline (FP-033); `abilities` reopens the selection (FP-034); `spells` forgets every spell (FP-182). */
export type ResetKind = 'points' | 'abilities' | 'spells'

export function useReset(id: string, kind: ResetKind) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: () => apiRequest<Actor>(`${path(id)}/${kind}/reset`, { method: 'POST' }),
    onSuccess: () => invalidate(),
  })
}

type StatusText = components['schemas']['StatusText']

/** FP-038: the player's own status effects; without `effectId` a new one is added. Modifiers stay as they are. */
export function useSaveStatusEffect(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: ({ effectId, text }: { effectId?: string; text: StatusText }) =>
      effectId
        ? apiRequest<Actor>(`${path(id)}/status-effects/${encodeURIComponent(effectId)}`, { method: 'PUT', body: text })
        : apiRequest<Actor>(`${path(id)}/status-effects`, { method: 'POST', body: text }),
    onSuccess: () => invalidate(),
  })
}

export function useRemoveStatusEffect(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: (effectId: string) =>
      apiRequest<Actor>(`${path(id)}/status-effects/${encodeURIComponent(effectId)}`, { method: 'DELETE' }),
    onSuccess: () => invalidate(),
  })
}

type Ability = Actor['abilities'][number]

/** FP-034: an ability of the player's own; the backend refuses a known name or one beyond the limit. */
export function useAddAbility(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: (ability: Ability) => apiRequest<Actor>(`${path(id)}/abilities`, { method: 'POST', body: ability }),
    onSuccess: () => invalidate(),
  })
}

export function useForgetAbility(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: (name: string) =>
      apiRequest<Actor>(`${path(id)}/abilities?${new URLSearchParams({ name }).toString()}`, { method: 'DELETE' }),
    onSuccess: () => invalidate(),
  })
}

/** FP-182: a spell of the player's own; the backend refuses a known name or one beyond the limit. */
export function useAddSpell(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: (text: components['schemas']['SpellText']) => apiRequest<Actor>(`${path(id)}/spells`, { method: 'POST', body: text }),
    onSuccess: () => invalidate(),
  })
}

export function useRemoveSpell(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: (spellId: string) => apiRequest<Actor>(`${path(id)}/spells/${encodeURIComponent(spellId)}`, { method: 'DELETE' }),
    onSuccess: () => invalidate(),
  })
}

/** FP-182: the oldest spell waiting at the limit replaces `forgetSpellId`, or is let go (`null`). */
export function useSwapSpell(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: (forgetSpellId: string | null) =>
      apiRequest<Actor>(`${path(id)}/spell-swap`, { method: 'POST', body: { forget_spell_id: forgetSpellId } }),
    onSuccess: () => invalidate(),
  })
}
