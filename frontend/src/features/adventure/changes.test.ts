import { describe, expect, test } from 'vitest'
import type { TurnRecord } from '../../api/sse'
import i18n from '../../i18n'
import { groupChanges, type Change } from './changes'
import { describeChange } from './describeChange'

const applied = (...changes: object[]) => changes.map((change) => ({ change, commands: [] }))
const turn = (changes: object[], eventChanges: object[] = []) =>
  ({ applied: applied(...changes), events: [{ applied: applied(...eventChanges) }] }) as unknown as TurnRecord

describe('groupChanges', () => {
  test('[FP-026] groups in display order, includes event changes, hides plans, mysteries and hidden trackers', () => {
    const groups = groupChanges(
      turn(
        [
          { type: 'consume', thing_id: 'bread-loaf', quantity: 1 },
          { type: 'need', actor_id: 'player', bar_id: 'hunger', direction: 'decrease', magnitude: 'medium' },
          { type: 'schedule_event', event: 'An ambush', location_id: 'x' },
          { type: 'tracker', action: 'set', name: 'Alarm', hidden_from_player: true },
        ],
        [{ type: 'time_passed', minutes: 30 }],
      ),
    )
    expect(groups.map((group) => [group.category, group.changes.map((c) => c.type)])).toEqual([
      ['time', ['time_passed']],
      ['needs', ['need']],
      ['inventory', ['consume']],
    ])
  })
})

describe('describeChange', () => {
  test('[FP-026] words a change in the UI language with the names of the scene', async () => {
    const t = await i18n.cloneInstance().changeLanguage('de')
    const need = { type: 'need', actor_id: 'player', bar_id: 'Hunger', direction: 'decrease', magnitude: 'medium' } as Change
    const nameOf = (id: string | null | undefined) => (id === 'player' ? 'Ash' : (id ?? ''))
    expect(describeChange(need, t, nameOf, 'de')).toBe('Ash, Hunger: deutlich gesunken')
    expect(describeChange({ type: 'currency', amount: -3 } as Change, t, nameOf, 'de')).toBe('Geld: -3')
    const respect = { type: 'disposition', actor_id: 'hale', kind: 'respect', direction: 'decrease' } as Change
    const trust = { ...respect, kind: 'trust' } as Change
    const hale = (id: string | null | undefined) => (id === 'hale' ? 'Wachtmeister Hale' : (id ?? ''))
    expect(describeChange(respect, t, hale, 'de')).toBe('Wachtmeister Hale: Respekt sinkt')
    expect(describeChange(trust, t, hale, 'de')).toBe('Wachtmeister Hale: Vertrauen sinkt')
    const moved = { type: 'player_moved', location_id: 'old-mill', companion_ids: [] } as Change
    expect(describeChange(moved, t, nameOf, 'de')).toBe('Du wirst an einen anderen Ort gebracht')
    const hurt = { type: 'damage', actor_id: 'player', severity: 'low', reason: 'Dornen' } as Change
    expect(describeChange(hurt, t, nameOf, 'de')).toBe('Ash wird verletzt (leicht): Dornen')
    expect(describeChange({ ...hurt, reason: '' } as Change, t, nameOf, 'de')).toBe('Ash wird verletzt (leicht)')
    const door = { type: 'description', target_id: 'Tür', description: 'Sie hängt schief.' } as Change
    expect(describeChange(door, t, nameOf, 'de')).toBe('Tür: Sie hängt schief.')
    const done = { type: 'objective_completed', quest_id: 'q1', objective_id: 'o2' } as Change
    const quests = [{ id: 'q1', name: 'Der Zaun', objectives: [{ id: 'o2', description: 'Holz holen' }] }] as never
    expect(describeChange(done, t, nameOf, 'de', quests)).toBe('Questziel erfüllt: Holz holen (Der Zaun)')
    expect(describeChange(done, t, nameOf, 'de')).toBe('Ein Questziel ist erfüllt')
  })
})
