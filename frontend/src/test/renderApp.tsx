import { render, waitFor } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterAll, afterEach, beforeAll, expect } from 'vitest'
import type { components } from '../api/schema'
import { createQueryClient, Providers, routes } from '../app/App'

type Schemas = components['schemas']

export const api = (path: string) => `/api/v1${path}`

export const campaign = (overrides: Partial<Schemas['Campaign']> = {}): Schemas['Campaign'] => ({
  id: 'valley-days',
  name: 'Valley Days',
  created_at: '2026-10-01T08:00:00Z',
  updated_at: '2026-10-17T19:30:00Z',
  schema_version: 1,
  version: 3,
  last_turn: 4,
  ...overrides,
})

export const snapshot = (overrides: Partial<Schemas['SnapshotInfo']> = {}): Schemas['SnapshotInfo'] => ({
  id: 'snap-1',
  seq: 1,
  turn: 2,
  reason: 'autosave',
  created_at: '2026-10-16T10:00:00Z',
  ...overrides,
})

export const aiHealth = (status: Schemas['AIHealth']['status']): Schemas['AIHealth'] => ({
  status,
  providers: status === 'configured' ? [{ name: 'local', model: 'ollama/llama3' }] : [],
  routes: {},
  errors: status === 'misconfigured' ? ['AI_PROVIDERS is not valid JSON'] : [],
})

export const problem = (status: number, code: Schemas['Problem']['code'], requestId = 'req-42') =>
  HttpResponse.json(
    { type: 'about:blank', title: code, status, code, request_id: requestId } satisfies Schemas['Problem'],
    { status },
  )

// ponytail: actors and locations have ~40 fields each; the adventure view reads only these
export const scene = (overrides: Partial<Schemas['SceneView']> = {}): Schemas['SceneView'] =>
  ({
    time: { day_index: 31, minute: 480 },
    clock: {
      time: { day_index: 31, minute: 480 },
      segment: 'day',
      date: { year: 1, month: 1, day: 1, weekday: 0, season: 0, holiday: null },
      lighting: null,
    },
    weather: { exposure: 'exposed', weather: null, region_id: 'millbrook' },
    location: { id: 'village-green', name: 'Village Green', description: 'Benches and the smell of bread.', region_id: 'millbrook' },
    region: { id: 'millbrook', name: 'Millbrook Hamlet' },
    player: { id: 'player', name: 'Ash', health: 10, attributes: {} },
    present: [{ id: 'hedda-brook', name: 'Hedda Brook', short_description: 'A farmer.', health: 10, attributes: {} }],
    things: [{ thing: { id: 'rain-barrel', name: 'Rain Barrel' }, count: 1 }],
    exits: [
      { id: 'to-mill', name: 'Old Mill', travel_minutes: 5, to_location_id: 'old-mill', to_region_id: 'millbrook', explored: false },
    ],
    aboard: null,
    language: 'en',
    ui_theme: null,
    ...overrides,
  }) as unknown as Schemas['SceneView']

export const historyEntry = (overrides: Partial<Schemas['HistoryEntry']> = {}): Schemas['HistoryEntry'] => ({
  id: 'h1',
  role: 'assistant',
  kind: 'intro',
  content: 'Morning mist lies on the Village Green.',
  summary: '',
  ...overrides,
})

export const calendarView = (clock = scene().clock): Schemas['CalendarView'] =>
  ({
    calendar: {
      year_name: '',
      months: [
        { name: 'Thaw', days: 31, season: 0 },
        { name: 'Mud', days: 28, season: 0 },
      ],
      weekdays: ['Moonday', 'Fireday'],
      seasons: [],
      holidays: [],
    },
    clock,
  }) as unknown as Schemas['CalendarView']

/** Defaults every screen of the shell may ask for; tests override per case with `server.use`. */
export const server = setupServer(
  http.get(api('/ai/health'), () => HttpResponse.json(aiHealth('configured'))),
  http.get(api('/campaigns'), () => HttpResponse.json([])),
  http.get(api('/campaigns/:id'), () => HttpResponse.json(campaign())),
  http.get(api('/campaigns/:id/scene'), () => HttpResponse.json(scene())),
  http.get(api('/campaigns/:id/history'), () => HttpResponse.json([historyEntry()])),
  http.get(api('/campaigns/:id/calendar'), () => HttpResponse.json(calendarView())),
)
beforeAll(() => server.listen({ onUnhandledFrame: 'error' }))
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

/** The real routes and providers in memory, without retries so error states show at once. */
export function renderApp(path = '/') {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  const client = createQueryClient(false)
  render(
    <Providers client={client}>
      <RouterProvider router={router} />
    </Providers>,
  )
  /** Resolves once no query is in flight, e.g. before asserting that something stays hidden. */
  const settled = () => waitFor(() => expect(client.isFetching()).toBe(0))
  return { router, settled }
}
