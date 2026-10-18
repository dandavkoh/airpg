import { describe, expect, test } from 'vitest'
import type { components } from '../api/schema'
import { clockParts } from './gameTime'

const calendar = {
  year_name: '',
  segments: { dawn: 360, day: 480, dusk: 1080, night: 1200 },
  months: [
    { name: 'Frostmond', days: 30, season: 0 },
    { name: 'Saatmond', days: 30, season: 1 },
  ],
  weekdays: ['Mondtag', 'Feuertag'],
  seasons: [],
  holidays: [{ name: 'Saatfest', description: '', month: 1, day: 3 }],
} as components['schemas']['Calendar']

describe('clockParts', () => {
  test('[FP-070] names come from the world calendar by index, numbers and time from Intl', () => {
    const clock = {
      time: { day_index: 32, minute: 14 * 60 + 5 },
      segment: 'day',
      date: { year: 1, month: 1, day: 3, weekday: 0, season: 1, holiday: 0 },
      lighting: null,
    } as const
    expect(clockParts(calendar, clock, 'de')).toEqual({
      weekday: 'Mondtag',
      month: 'Saatmond',
      day: '3',
      year: '1',
      time: '14:05',
      holiday: 'Saatfest',
    })
    expect(clockParts(calendar, clock, 'en').time).toBe('2:05 PM')
  })
})
