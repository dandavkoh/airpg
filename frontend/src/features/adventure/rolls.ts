import type { TurnRecord } from '../../api/sse'
import type { RollView } from '../../design/game/RollCard'
import type { RollEvent } from './useTurn'

export const rollOfEvent = (roll: RollEvent): RollView => ({
  check: roll.check,
  die: roll.die,
  total: roll.total,
  dc: roll.dc,
  degree: roll.outcome ?? null,
})

export function rollOfTurn(turn: TurnRecord): RollView | null {
  if (!turn.roll) return null
  const { result } = turn.roll
  return {
    check: turn.roll.skill ?? turn.roll.attribute,
    die: result.die,
    total: result.total,
    dc: result.dc,
    degree: result.degree,
    parts: { skill: result.skill, attribute: result.attribute_bonus, circumstance: result.circumstance },
  }
}
