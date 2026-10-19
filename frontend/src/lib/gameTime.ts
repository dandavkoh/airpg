import type { components } from '../api/schema'
import { startDateOf } from './calendar'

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

type GameTime = components['schemas']['GameTime']

/**
 * A stored moment `{day_index, minute}` as "month day, time" for lists (display only): the month and day
 * follow the calendar like the backend's `date_of` (`lib/calendar.ts`), the time of day comes from `Intl`.
 */
export function momentText(calendar: Calendar, moment: GameTime, language: string): { month: string; day: string; time: string } {
  const date = startDateOf(calendar, moment)
  return {
    month: calendar.months[date.month]?.name ?? '',
    day: new Intl.NumberFormat(language).format(date.day),
    time: new Intl.DateTimeFormat(language, { hour: 'numeric', minute: '2-digit', timeZone: 'UTC' }).format(
      Date.UTC(2000, 0, 1, Math.floor(moment.minute / MINUTES_PER_HOUR), moment.minute % MINUTES_PER_HOUR),
    ),
  }
}
