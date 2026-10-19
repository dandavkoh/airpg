/**
 * `?action=<text>` on the adventure route drafts an action in the input (e.g. "I cast Spark." from the
 * spell list, FP-182); the player sends it. The adventure view removes the parameter after reading it.
 */
export const ACTION_PARAM = 'action'
