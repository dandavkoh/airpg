/**
 * An open choice blocks turns and moves (FP-020, 409 `pending_choice`). Any view of a campaign
 * opens its dialog by setting `?choose=<kind>`; the campaign layout shows it.
 */
export const CHOICE_PARAM = 'choose'

export type Choice = 'quest_offer' | 'ability_selection'

const CHOICES: readonly string[] = ['quest_offer', 'ability_selection'] satisfies Choice[]

export const asChoice = (value: string | null): Choice | null =>
  value !== null && CHOICES.includes(value) ? (value as Choice) : null

/** The machine part of a 409 detail (`quest_offer: …`, `ability_selection: …`). */
export const choiceOf = (detail: string | null): Choice =>
  detail?.startsWith('ability_selection') ? 'ability_selection' : 'quest_offer'
