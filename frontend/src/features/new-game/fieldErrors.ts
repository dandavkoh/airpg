import type { TFunction } from 'i18next'
import { ApiError } from '../../api/client'

/**
 * 422 field errors by path, translated by their `type` (`fieldErrors.<type>`, the backend's English
 * `msg` as fallback). `prefix` puts paths of a request body in place, e.g. `character.` for the check.
 */
export function fieldMessages(error: unknown, t: TFunction, prefix = ''): Record<string, string> {
  if (!(error instanceof ApiError)) return {}
  return Object.fromEntries(
    error.errors.map((e) => {
      const path = e.loc.filter((part, i) => i > 0 || part !== 'body').join('.')
      return [prefix + path, e.type ? t(`fieldErrors.${e.type}`, { defaultValue: e.msg }) : e.msg]
    }),
  )
}
