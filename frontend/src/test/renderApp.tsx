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

/** Defaults every screen of the shell may ask for; tests override per case with `server.use`. */
export const server = setupServer(
  http.get(api('/ai/health'), () => HttpResponse.json(aiHealth('configured'))),
  http.get(api('/campaigns'), () => HttpResponse.json([])),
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
