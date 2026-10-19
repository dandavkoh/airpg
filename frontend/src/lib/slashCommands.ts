/**
 * Slash commands (FP-160–162, legacy `slashcommands/*.js`): typed into the action field, they map to API
 * calls instead of a turn. Arguments are ids, names or numbers, never free text the code would interpret.
 * Game master commands (`gm`) are offered only in that mode; the backend refuses them otherwise (403).
 */
export type ArgKind = 'number' | 'actor' | 'location' | 'need' | 'name'

export interface ArgSpec {
  name: string
  kind: ArgKind
  optional?: boolean
}

export interface SlashCommand {
  name: string
  gm: boolean
  args: readonly ArgSpec[]
}

const actor = (optional = true): ArgSpec => ({ name: 'actor', kind: 'actor', optional })
const number = (name: string, optional = false): ArgSpec => ({ name, kind: 'number', optional })

export const SLASH_COMMANDS: readonly SlashCommand[] = [
  { name: 'help', gm: false, args: [] },
  { name: 'weather', gm: false, args: [] },
  { name: 'calendar_info', gm: false, args: [] },
  { name: 'vehicle_status', gm: false, args: [] },
  { name: 'world_outline', gm: false, args: [] },
  { name: 'scheduled', gm: false, args: [] },
  { name: 'scene_summaries', gm: false, args: [] },
  { name: 'export_history', gm: false, args: [] },
  { name: 'list_npcs', gm: true, args: [] },
  { name: 'locate', gm: true, args: [{ name: 'name', kind: 'name' }] },
  { name: 'plot_analysis', gm: true, args: [] },
  { name: 'awardxp', gm: true, args: [number('amount'), actor()] },
  { name: 'heal', gm: true, args: [actor()] },
  { name: 'kill', gm: true, args: [actor(false)] },
  { name: 'incapacitate', gm: true, args: [actor(false)] },
  { name: 'setlevel', gm: true, args: [number('level'), actor()] },
  { name: 'needbars', gm: true, args: [{ name: 'need', kind: 'need' }, number('value'), actor()] },
  { name: 'refill_needs', gm: true, args: [actor()] },
  { name: 'teleport', gm: true, args: [{ name: 'location', kind: 'location' }] },
  { name: 'time', gm: true, args: [number('minutes')] },
  { name: 'set_last_seen', gm: true, args: [number('minutes')] },
  { name: 'respec_skills', gm: true, args: [actor()] },
  { name: 'respec_abilities', gm: true, args: [number('from_level'), number('to_level', true), actor()] },
]

export type ArgValue = string | number
export type Parsed =
  | { ok: true; command: SlashCommand; values: Partial<Record<string, ArgValue>> }
  | { ok: false; error: 'unknown' | 'gm_only' | 'missing' | 'not_a_number' | 'too_many'; command?: string; arg?: string }

export const isSlash = (text: string) => text.trimStart().startsWith('/')

/** Commands whose name starts with what was typed after the slash, while no argument is typed yet. */
export function completions(text: string, gameMaster: boolean): SlashCommand[] {
  const typed = text.trimStart()
  if (!typed.startsWith('/') || /\s/.test(typed)) return []
  const prefix = typed.slice(1).toLowerCase()
  return SLASH_COMMANDS.filter((c) => (gameMaster || !c.gm) && c.name.startsWith(prefix))
}

/** Splits `/name a "two words" 3` into the command and its arguments by their kinds. */
export function parseSlash(text: string, gameMaster: boolean): Parsed {
  const tokens = [...text.trim().slice(1).matchAll(/"([^"]*)"|(\S+)/g)].map((m) => m[1] ?? m[2] ?? '')
  const [name = '', ...rest] = tokens
  const command = SLASH_COMMANDS.find((c) => c.name === name.toLowerCase())
  if (!command) return { ok: false, error: 'unknown', command: name }
  if (command.gm && !gameMaster) return { ok: false, error: 'gm_only', command: name }
  const values: Partial<Record<string, ArgValue>> = {}
  const last = command.args.at(-1)
  for (const arg of command.args) {
    const token = arg.kind === 'name' && arg === last ? rest.splice(0).join(' ') : rest[0]
    if (token === undefined || token === '') {
      if (!arg.optional) return { ok: false, error: 'missing', command: command.name, arg: arg.name }
      continue
    }
    if (arg.kind === 'number') {
      const value = Number(token)
      if (!Number.isInteger(value)) {
        if (arg.optional) continue // an optional number may be left out before the next argument
        return { ok: false, error: 'not_a_number', command: command.name, arg: arg.name }
      }
      values[arg.name] = value
    } else values[arg.name] = token
    if (arg.kind !== 'name' || arg !== last) rest.shift()
  }
  if (rest.length > 0) return { ok: false, error: 'too_many', command: command.name }
  return { ok: true, command, values }
}

/** The usage line, e.g. `/awardxp <amount> [actor]`. */
export const usage = (command: SlashCommand) =>
  [`/${command.name}`, ...command.args.map((a) => (a.optional ? `[${a.name}]` : `<${a.name}>`))].join(' ')
