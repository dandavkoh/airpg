import type { CharacterSpec, WorldProfileEntry } from '../../api/queries/worldProfiles'

export const STEPS = ['world', 'character', 'points', 'summary'] as const
export type Step = (typeof STEPS)[number]

/** What the form collects; the backend validates all of it (frontend/AGENTS.md §6). */
export interface Draft {
  profileId: string
  /** Campaign name. */
  name: string
  /** Narration language (BCP-47), independent of the UI language (NF-12). */
  language: string
  character: CharacterSpec
}

/** A template value only if the profile still offers it; a profile without a list takes any. */
const offered = (value: string | undefined, choices: readonly string[] | undefined): string =>
  value && (!choices?.length || choices.includes(value)) ? value : ''

/**
 * The starting character: name and description from the profile's player defaults, class, race and gender
 * from its template (class and race only while the profile lists them); no points are spent, the player
 * spends them in step 3.
 */
export function characterOf({ profile, character }: WorldProfileEntry): CharacterSpec {
  return {
    name: profile.default_player_name ?? '',
    description: profile.default_player_description ?? '',
    class_name: offered(character?.class_name, profile.available_classes),
    race: offered(character?.race, profile.available_races),
    gender: character?.gender ?? '',
    attributes: {},
    skills: {},
  }
}

/** Which step shows a 422 field error of `POST /campaigns`. */
export function stepOf(path: string): Step {
  if (path.startsWith('character.attributes') || path.startsWith('character.skills')) return 'points'
  if (path.startsWith('character')) return 'character'
  return 'world'
}

/** Common narration languages offered as suggestions; any BCP-47 code can be typed. */
export const LANGUAGE_SUGGESTIONS = ['en', 'de', 'fr', 'es', 'it', 'pt', 'nl', 'pl', 'cs', 'sv', 'da', 'nb', 'fi', 'ru', 'uk', 'tr', 'ja', 'zh', 'ko'] as const
