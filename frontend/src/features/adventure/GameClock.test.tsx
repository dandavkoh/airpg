import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, test } from 'vitest'
import { api, calendarView, renderApp, scene, server } from '../../test/renderApp'

const PATH = '/campaigns/valley-days'

const clock = {
  time: { day_index: 40, minute: 1230 },
  segment: 'night' as const,
  date: { year: 3, month: 1, day: 9, weekday: 1, season: 1, holiday: 0 },
  lighting: 'Lanterns light the lanes.',
}

const calendar = () => {
  const view = calendarView(clock)
  return {
    ...view,
    calendar: {
      ...view.calendar,
      year_name: 'Year of the Reed',
      seasons: [
        { name: 'Frost', start_month: 0, start_day: 1 },
        { name: 'Bloom', start_month: 1, start_day: 1 },
      ],
      holidays: [{ name: 'Lantern Night', month: 1, day: 9 }],
    },
  }
}

const sceneArea = () => screen.getByRole('complementary', { name: 'Scene' })

describe('GameClock', () => {
  test('[FP-070] [FP-071] date, time, segment, season and weather come from indices and world data', async () => {
    server.use(
      http.get(api('/campaigns/:id/calendar'), () => HttpResponse.json(calendar())),
      http.get(api('/campaigns/:id/scene'), () =>
        HttpResponse.json(
          scene({
            clock,
            weather: {
              exposure: 'sheltered',
              region_id: 'millbrook',
              weather: { season: 'Bloom', name: 'Drizzle', description: 'A fine, cold rain.', duration_minutes: 120, next_change_minutes: 58000 },
            },
          }),
        ),
      ),
    )
    renderApp(PATH)
    const time = await within(await screen.findByRole('complementary', { name: 'Scene' })).findByRole('group', {
      name: 'Time and weather',
    })
    expect(time).toHaveTextContent('Fireday, Mud 9, 8:30 PM')
    expect(time).toHaveTextContent('Year 3 (Year of the Reed)')
    expect(time).toHaveTextContent('Night')
    expect(time).toHaveTextContent('Season: Bloom')
    expect(time).toHaveTextContent('Lantern Night')
    expect(time).toHaveTextContent('Lanterns light the lanes.')
    expect(time).toHaveTextContent('Drizzle (sheltered)')
    expect(time).toHaveTextContent('A fine, cold rain.')
  })

  test('[FP-071] indoors there is no weather', async () => {
    server.use(
      http.get(api('/campaigns/:id/scene'), () =>
        HttpResponse.json(scene({ weather: { exposure: 'none', weather: null, region_id: null } })),
      ),
    )
    renderApp(PATH)
    await screen.findByRole('complementary', { name: 'Scene' })
    expect(await within(sceneArea()).findByText('Indoors – no weather.')).toBeInTheDocument()
  })

  test('[FP-071] outdoors in a region without weather says so', async () => {
    server.use(
      http.get(api('/campaigns/:id/scene'), () =>
        HttpResponse.json(scene({ weather: { exposure: 'exposed', weather: null, region_id: null } })),
      ),
    )
    renderApp(PATH)
    await screen.findByRole('complementary', { name: 'Scene' })
    expect(await within(sceneArea()).findByText('No weather here.')).toBeInTheDocument()
  })

  test('[FP-070] numbers and times follow the UI language, names stay world data', async () => {
    const { default: i18n } = await import('i18next')
    await i18n.changeLanguage('de')
    try {
      server.use(
        http.get(api('/campaigns/:id/calendar'), () => HttpResponse.json(calendar())),
        http.get(api('/campaigns/:id/scene'), () => HttpResponse.json(scene({ clock }))),
      )
      renderApp(PATH)
      const time = await screen.findByRole('group', { name: 'Zeit und Wetter' })
      expect(time).toHaveTextContent('Fireday, 9. Mud, 20:30')
      expect(time).toHaveTextContent('Nacht')
      expect(time).toHaveTextContent('Jahreszeit: Bloom')
    } finally {
      await i18n.changeLanguage('en')
    }
  })
})
