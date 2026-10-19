import { describe, expect, test } from 'vitest'
import { completions, parseSlash, usage, SLASH_COMMANDS } from './slashCommands'

describe('slash commands', () => {
  test('[FP-160] completion offers the commands starting with what was typed, game master ones only in that mode', () => {
    expect(completions('/he', false).map((c) => c.name)).toEqual(['help'])
    expect(completions('/he', true).map((c) => c.name)).toEqual(['help', 'heal'])
    expect(completions('/heal me', true)).toEqual([])
    expect(completions('hello', true)).toEqual([])
  })

  test('[FP-162] arguments are read by their kind; an optional number may be left out', () => {
    expect(parseSlash('/awardxp 50 "Hedda Brook"', true)).toMatchObject({ ok: true, values: { amount: 50, actor: 'Hedda Brook' } })
    expect(parseSlash('/respec_abilities 2 hedda', true)).toMatchObject({ ok: true, values: { from_level: 2, actor: 'hedda' } })
    expect(parseSlash('/respec_abilities 2 3', true)).toMatchObject({ ok: true, values: { from_level: 2, to_level: 3 } })
    expect(parseSlash('/locate Old Tom', true)).toMatchObject({ ok: true, values: { name: 'Old Tom' } })
  })

  test('[FP-160] unknown, game-master-only, missing, non-numeric and surplus arguments are named', () => {
    expect(parseSlash('/fly', true)).toMatchObject({ ok: false, error: 'unknown', command: 'fly' })
    expect(parseSlash('/kill hedda', false)).toMatchObject({ ok: false, error: 'gm_only' })
    expect(parseSlash('/kill', true)).toMatchObject({ ok: false, error: 'missing', arg: 'actor' })
    expect(parseSlash('/time soon', true)).toMatchObject({ ok: false, error: 'not_a_number', arg: 'minutes' })
    expect(parseSlash('/help me now', true)).toMatchObject({ ok: false, error: 'too_many' })
  })

  test('[FP-160] every command has a usage line', () => {
    expect(SLASH_COMMANDS.map(usage)).toContain('/awardxp <amount> [actor]')
  })
})
