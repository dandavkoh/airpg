import type { WorldProfile } from '../../api/queries/worldProfiles'
import { ID_MAX, LABEL_MAX, LONG_TEXT_MAX, TEXT_MAX } from '../../lib/limits'

export const SECTIONS = ['general', 'story', 'player', 'factions', 'calendar', 'rules', 'images'] as const
export type Section = (typeof SECTIONS)[number]

export type FieldKind = 'text' | 'long' | 'lines' | 'number' | 'optionalId'
export type ProfileKey = keyof WorldProfile & string
export interface FieldSpec {
  key: ProfileKey
  kind: FieldKind
}

const spec = (kind: FieldKind, ...keys: ProfileKey[]): FieldSpec[] => keys.map((key) => ({ key, kind }))

/** The plain fields of each section (legacy `views/settings.njk`); special editors are added by the page. */
export const FIELDS: Record<Section, readonly FieldSpec[]> = {
  general: [
    ...spec('text', 'name', 'language'),
    ...spec('long', 'description', 'theme'),
    ...spec('text', 'genre', 'tone', 'difficulty', 'magic_level', 'tech_level', 'starting_location_type', 'currency_name', 'currency_name_plural'),
    ...spec('long', 'currency_notes'),
  ],
  story: [
    ...spec('long', 'writing_style_notes', 'context_preamble', 'character_instructions', 'starting_location_instructions'),
    ...spec('lines', 'custom_slop_words'),
  ],
  player: [
    ...spec('text', 'default_player_name'),
    ...spec('long', 'default_player_description'),
    ...spec('number', 'starting_currency', 'starting_level'),
    ...spec('lines', 'available_classes', 'available_races', 'default_skills'),
  ],
  factions: spec('number', 'default_faction_count'),
  calendar: [],
  rules: [
    ...spec('optionalId', 'hiding_attribute', 'hiding_skill', 'perception_attribute', 'perception_skill'),
    ...spec('text', 'module_label', 'implant_label'),
  ],
  images: spec('long', 'image_prefix_character', 'image_prefix_item', 'image_prefix_location', 'image_prefix_scenery'),
}

const LABELS: readonly ProfileKey[] = [
  'name',
  'difficulty',
  'starting_location_type',
  'currency_name',
  'currency_name_plural',
  'default_player_name',
  'module_label',
  'implant_label',
]

/** Characters a text field takes; lists and numbers have none. */
export function maxLengthOf({ key, kind }: FieldSpec): number | undefined {
  if (kind === 'optionalId') return ID_MAX
  if (kind !== 'text' && kind !== 'long') return undefined
  if (key === 'language') return undefined // a BCP-47 code, checked by pattern
  if (key === 'character_instructions') return LONG_TEXT_MAX
  return LABELS.includes(key) ? LABEL_MAX : TEXT_MAX
}

const SPECIAL: Partial<Record<ProfileKey, Section>> = {
  ui_theme: 'general',
  tonal_scale: 'story',
  default_factions: 'factions',
  module_slot_types: 'rules',
}

/** The section that shows a 422 error path of `StartProfile` (`profile.name`, `calendar.months.1.days`). */
export function sectionOf(path: string): Section {
  const [root, key = ''] = path.split('.')
  if (root === 'calendar' || root === 'start_time') return 'calendar'
  const special = SPECIAL[key as ProfileKey]
  if (special) return special
  return SECTIONS.find((section) => FIELDS[section].some((field) => field.key === key)) ?? 'general'
}

/** Errors under `prefix.`, keyed by the rest of the path. */
export const errorsUnder = (errors: Record<string, string>, prefix: string): Record<string, string> =>
  Object.fromEntries(
    Object.entries(errors)
      .filter(([path]) => path.startsWith(`${prefix}.`))
      .map(([path, message]) => [path.slice(prefix.length + 1), message]),
  )
