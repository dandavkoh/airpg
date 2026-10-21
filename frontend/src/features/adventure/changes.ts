import type { components } from '../../api/schema'
import type { TurnRecord } from '../../api/sse'

export type Change = components['schemas']['AppliedChange']['change']
type ChangeType = Change['type']

/** Groups in display order (legacy `turn-state-diff-drawer.js` CATEGORY_ORDER, adapted). */
export const CATEGORIES = ['time', 'character', 'needs', 'inventory', 'npcs', 'quests', 'relations', 'world'] as const
export type Category = (typeof CATEGORIES)[number]

/** `null`: game-master knowledge (plans, mysteries) that the player must not see in the summary. */
const CATEGORY: Record<ChangeType, Category | null> = {
  time_passed: 'time',
  damage: 'character',
  heal: 'character',
  status_gained: 'character',
  status_lost: 'character',
  xp: 'character',
  new_skill: 'character',
  condition: 'character',
  spell_learned: 'character',
  module_installed: 'character',
  module_removed: 'character',
  implant_installed: 'character',
  implant_removed: 'character',
  need: 'needs',
  item_appear: 'inventory',
  pick_up: 'inventory',
  drop: 'inventory',
  transfer: 'inventory',
  consume: 'inventory',
  item_used: 'inventory',
  currency: 'inventory',
  npc_appear: 'npcs',
  npc_arrival: 'npcs',
  npc_departure: 'npcs',
  defeated_enemy: 'npcs',
  hostile_to_friendly: 'npcs',
  party: 'npcs',
  hide: 'npcs',
  combat: 'npcs',
  quest_received: 'quests',
  objective_completed: 'quests',
  tracker: 'quests',
  disposition: 'relations',
  relationship: 'relations',
  faction_reputation: 'relations',
  player_moved: 'world',
  new_exit: 'world',
  description: 'world',
  vehicle_departs: 'world',
  danger_level: 'world',
  schedule_event: null,
  mystery: null,
}

/** The turn's applied changes, its events' included, in groups; hidden ones are left out. */
export function groupChanges(turn: TurnRecord): { category: Category; changes: Change[] }[] {
  const all = [...turn.applied, ...turn.events.flatMap((event) => event.applied)].map((applied) => applied.change)
  const visible = all.filter((change) => !(change.type === 'tracker' && change.hidden_from_player))
  return CATEGORIES.map((category) => ({
    category,
    changes: visible.filter((change) => CATEGORY[change.type] === category),
  })).filter((group) => group.changes.length > 0)
}
