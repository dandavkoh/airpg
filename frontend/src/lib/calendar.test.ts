import { describe, expect, test } from 'vitest'
import type { components } from '../api/schema'
import { startDateOf, startTimeOf } from './calendar'

const calendar = {
  months: [
    { name: 'Thaw', days: 31, season: 0 },
    { name: 'Mud', days: 28, season: 0 },
    { name: 'Bloom', days: 30, season: 0 },
  ],
  weekdays: ['One'],
  seasons: [{ name: 'Spring', start_month: 0, start_day: 1 }],
} as unknown as components['schemas']['Calendar']

describe('start date', () => {
  test('[FP-048] a day index is month and day of the world calendar, ignoring the year', () => {
    expect(startDateOf(calendar, { day_index: 0, minute: 0 })).toEqual({ month: 0, day: 1, hour: 0 })
    expect(startDateOf(calendar, { day_index: 31, minute: 480 })).toEqual({ month: 1, day: 1, hour: 8 })
    expect(startDateOf(calendar, { day_index: 89 + 59, minute: 1439 })).toEqual({ month: 2, day: 1, hour: 23 }) // next year
  })

  test('[FP-048] a chosen date maps back to the same day index', () => {
    for (const day_index of [0, 30, 31, 58, 59, 88]) {
      expect(startTimeOf(calendar, startDateOf(calendar, { day_index, minute: 600 }))).toEqual({ day_index, minute: 600 })
    }
  })
})
