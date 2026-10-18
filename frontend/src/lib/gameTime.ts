import type { components } from '../api/schema'

type Calendar = components['schemas']['Calendar']
type Clock = components['schemas']['Clock']

const MINUTES_PER_HOUR = 60

/** Names and numbers for one game moment; the sentence around them comes from the i18n catalog. */
export interface ClockParts {
  weekday: string
  month: string
  day: string
  year: string
  time: string
  holiday: string | null
}

/**
 * The backend's clock (`{day_index, minute}` and its calendar indices) in words: names are world
 * data in the campaign language, numbers and the time of day are formatted in the UI language.
 * Nothing is computed here but the display (architecture §7.6).
 */
export function clockParts(calendar: Calendar, clock: Clock, language: string): ClockParts {
  const { date, time } = clock
  const numbers = new Intl.NumberFormat(language)
  const holiday = date.holiday == null ? null : (calendar.holidays?.[date.holiday]?.name ?? null)
  return {
    weekday: calendar.weekdays[date.weekday] ?? '',
    month: calendar.months[date.month]?.name ?? '',
    day: numbers.format(date.day),
    year: numbers.format(date.year),
    time: new Intl.DateTimeFormat(language, { hour: 'numeric', minute: '2-digit', timeZone: 'UTC' }).format(
      Date.UTC(2000, 0, 1, Math.floor(time.minute / MINUTES_PER_HOUR), time.minute % MINUTES_PER_HOUR),
    ),
    holiday,
  }
}
