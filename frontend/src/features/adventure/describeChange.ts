import type { TFunction } from 'i18next'
import type { Quest } from '../../api/queries/adventure'
import type { Change } from './changes'

/** Display names for ids from the scene; unknown ids (things already gone) are shown as they are. */
export type NameOf = (id: string | null | undefined) => string

/** One change as a translated line. Values come unchanged from the turn; only their wording is added. */
export function describeChange(change: Change, t: TFunction, nameOf: NameOf, language: string, quests: readonly Quest[] = []): string {
  const signed = (n: number) => new Intl.NumberFormat(language, { signDisplay: 'always' }).format(n)
  const key = `adventure.change.${change.type}`
  switch (change.type) {
    case 'item_appear':
      return t(key, { name: change.name, quantity: signed(change.quantity ?? 1), actor: nameOf(change.actor_id) })
    case 'pick_up':
    case 'drop':
      return t(key, { actor: nameOf(change.actor_id), thing: nameOf(change.thing_id), quantity: change.quantity ?? 1 })
    case 'transfer':
      return t(key, {
        thing: nameOf(change.thing_id),
        quantity: change.quantity ?? 1,
        from: nameOf(change.from_actor_id),
        to: nameOf(change.to_actor_id),
      })
    case 'consume':
      return t(key, { thing: nameOf(change.thing_id), quantity: change.quantity ?? 1 })
    case 'item_used':
      return t(key, { thing: nameOf(change.thing_id), target: nameOf(change.target_actor_id) })
    case 'currency':
    case 'xp':
      return t(key, { amount: signed(change.amount) })
    case 'damage':
      return t(change.reason ? `${key}_reason` : key, {
        actor: nameOf(change.actor_id),
        severity: t(`adventure.severity.${change.severity}`),
        reason: change.reason,
      })
    case 'description':
      return t(key, { target: nameOf(change.target_id), description: change.description })
    case 'heal':
      return t(key, { actor: nameOf(change.actor_id), magnitude: t(`adventure.magnitude.${change.magnitude}`) })
    case 'need':
      return t(key, {
        actor: nameOf(change.actor_id),
        bar: change.bar_id,
        change: t(`adventure.need.${change.direction}_${change.magnitude}`),
      })
    case 'status_gained':
    case 'new_skill':
    case 'spell_learned':
    case 'npc_appear':
    case 'new_exit':
    case 'quest_received':
      return t(key, { name: change.name, actor: nameOf('actor_id' in change ? change.actor_id : null) })
    case 'objective_completed': {
      const quest = quests.find((q) => q.id === change.quest_id)
      const objective = quest?.objectives.find((o) => o.id === change.objective_id)
      return objective && quest
        ? t(`${key}_named`, { objective: objective.description, quest: quest.name })
        : t(key)
    }
    case 'tracker':
      return t(key, { name: change.name ?? change.tracker_id ?? '' })
    case 'disposition':
      return t(key, {
        actor: nameOf(change.actor_id),
        kind: t(`character.about.kind.${change.kind}`),
        direction: t(`adventure.direction.${change.direction}`),
      })
    case 'faction_reputation':
      return t(key, { faction: change.faction_id, direction: t(`adventure.direction.${change.direction}`) })
    case 'relationship':
      return t(key, { actor: nameOf(change.actor_id), target: nameOf(change.target_id), label: change.label })
    case 'time_passed':
      return t(key, { count: change.minutes })
    case 'danger_level':
      return t(key, { level: change.level })
    case 'combat':
      return t(`${key}_${change.state}`)
    case 'party':
      return t(`${key}_${change.action}`, { actor: nameOf(change.actor_id) })
    case 'condition':
      return t(`${key}_${change.outcome}`, { actor: nameOf(change.actor_id) })
    default:
      return t(key, { actor: nameOf('actor_id' in change ? change.actor_id : null) })
  }
}

