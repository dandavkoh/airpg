const MINUTES_PER_HOUR = 60
const MINUTES_PER_DAY = 24 * MINUTES_PER_HOUR

/** Minute of the day as the value of `<input type="time">` ("19:30"); input syntax, not display text. */
export const clockOf = (minute: number): string =>
  `${String(Math.floor(minute / MINUTES_PER_HOUR)).padStart(2, '0')}:${String(minute % MINUTES_PER_HOUR).padStart(2, '0')}`

/** The minute of the day of a time input's value, or null while it is incomplete. */
export function minuteOf(value: string): number | null {
  const match = /^(\d{2}):(\d{2})/.exec(value)
  if (!match) return null
  const minute = Number(match[1]) * MINUTES_PER_HOUR + Number(match[2])
  return minute < MINUTES_PER_DAY ? minute : null
}
