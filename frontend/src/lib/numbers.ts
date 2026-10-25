import { ApiError } from '../api/client'

/** Display only: numbers as the backend sent them, in the UI language (frontend/AGENTS.md §1a). */
export const signed = (value: number, language: string): string =>
  new Intl.NumberFormat(language, { signDisplay: 'exceptZero' }).format(value)

export const whole = (value: number, language: string): string =>
  new Intl.NumberFormat(language, { maximumFractionDigits: 0 }).format(value)

export const kilograms = (value: number, language: string): string =>
  new Intl.NumberFormat(language, { style: 'unit', unit: 'kilogram', maximumFractionDigits: 1 }).format(value)

export const minutes = (value: number, language: string): string =>
  new Intl.NumberFormat(language, { style: 'unit', unit: 'minute', unitDisplay: 'long' }).format(value)

/** Rule code of a refused action: a 422 detail reads `<code>: <English message>`. */
export const refusalCode = (error: Error): string | undefined =>
  error instanceof ApiError && error.status === 422 ? error.detail?.split(':')[0] : undefined

export const shortMinutes = (value: number, language: string): string =>
  new Intl.NumberFormat(language, { style: 'unit', unit: 'minute', unitDisplay: 'short' }).format(value)

/** A game day has a fixed length (backend `MINUTES_PER_DAY`); display only. */
const MINUTES_PER_DAY = 1440
const MINUTES_PER_HOUR = 60

/** "2 days, 5 hours" (whole minutes only below an hour), in the UI language. */
export function durationText(total: number, language: string): string {
  const unit = (value: number, name: 'day' | 'hour' | 'minute') =>
    new Intl.NumberFormat(language, { style: 'unit', unit: name, unitDisplay: 'long' }).format(value)
  const days = Math.floor(total / MINUTES_PER_DAY)
  const hours = Math.floor((total % MINUTES_PER_DAY) / MINUTES_PER_HOUR)
  const parts = [days > 0 && unit(days, 'day'), hours > 0 && unit(hours, 'hour')].filter((part): part is string => Boolean(part))
  if (parts.length === 0) return unit(total, 'minute')
  return new Intl.ListFormat(language, { style: 'long', type: 'unit' }).format(parts)
}
