import type { components } from '../api/schema'

type Calendar = components['schemas']['Calendar']
type GameTime = components['schemas']['GameTime']

const MINUTES_PER_HOUR = 60

/** A start date in the world's calendar: month index, 1-based day, full hour. The year is not chosen. */
export interface StartDate {
  month: number
  day: number
  hour: number
}

/** Same arithmetic as the backend's `date_of` (`app/domain/world/clock.py`), without the year. */
export function startDateOf(calendar: Calendar, time: GameTime): StartDate {
  const yearDays = calendar.months.reduce((sum, month) => sum + month.days, 0)
  let rest = time.day_index % yearDays
  let month = 0
  while (rest >= (calendar.months[month]?.days ?? Infinity)) {
    rest -= calendar.months[month]?.days ?? 0
    month += 1
  }
  return { month, day: rest + 1, hour: Math.floor(time.minute / MINUTES_PER_HOUR) }
}

/** The game time a start date stands for, in the first year. */
export function startTimeOf(calendar: Calendar, date: StartDate): GameTime {
  const before = calendar.months.slice(0, date.month).reduce((sum, month) => sum + month.days, 0)
  return { day_index: before + date.day - 1, minute: date.hour * MINUTES_PER_HOUR }
}

/** A full hour as clock time in the UI language, e.g. "8:00" (de) or "8:00 AM" (en). */
export const formatHour = (hour: number, language: string): string =>
  new Intl.DateTimeFormat(language, { hour: 'numeric', minute: '2-digit', timeZone: 'UTC' }).format(
    Date.UTC(2000, 0, 1, hour),
  )
