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

/** The profile's character template, else its default name and description. */
export function characterOf({ profile, character }: WorldProfileEntry): CharacterSpec {
  return (
    character ?? {
      name: profile.default_player_name,
      description: profile.default_player_description,
      class_name: '',
      race: '',
      gender: '',
      attributes: {},
      skills: {},
    }
  )
}

/** Which step shows a 422 field error of `POST /campaigns`. */
export function stepOf(path: string): Step {
  if (path.startsWith('character.attributes') || path.startsWith('character.skills')) return 'points'
  if (path.startsWith('character')) return 'character'
  return 'world'
}

/** Common narration languages offered as suggestions; any BCP-47 code can be typed. */
export const LANGUAGE_SUGGESTIONS = ['en', 'de', 'fr', 'es', 'it', 'pt', 'nl', 'pl', 'cs', 'sv', 'da', 'nb', 'fi', 'ru', 'uk', 'tr', 'ja', 'zh', 'ko'] as const

const MAX_ID_LENGTH = 64

/** A profile id from its name ("Grüne Täler" → "grune-taler"); the backend checks the format and refuses taken ids (409). */
export const profileIdOf = (name: string): string =>
  name
    .normalize('NFKD')
    .replace(/\p{M}/gu, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, MAX_ID_LENGTH)
