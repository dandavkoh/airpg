import { ApiError } from '../../api/client'

/** Display only: numbers as the backend sent them, in the UI language (frontend/AGENTS.md §1a). */
export const signed = (value: number, language: string): string =>
  new Intl.NumberFormat(language, { signDisplay: 'exceptZero' }).format(value)

export const whole = (value: number, language: string): string =>
  new Intl.NumberFormat(language, { maximumFractionDigits: 0 }).format(value)

export const minutes = (value: number, language: string): string =>
  new Intl.NumberFormat(language, { style: 'unit', unit: 'minute', unitDisplay: 'long' }).format(value)

/** Rule code of a refused action: a 422 detail reads `<code>: <English message>`. */
export const refusalCode = (error: Error): string | undefined =>
  error instanceof ApiError && error.status === 422 ? error.detail?.split(':')[0] : undefined
