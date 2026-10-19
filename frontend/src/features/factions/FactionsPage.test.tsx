import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { beforeEach, describe, expect, test } from 'vitest'
import type { components } from '../../api/schema'
import { api, problem, renderApp, server } from '../../test/renderApp'

type Schemas = components['schemas']
const PATH = '/campaigns/valley-days/factions'

const faction = (id: string, name: string, overrides: Partial<Schemas['Faction']> = {}): Schemas['Faction'] =>
  ({
    id,
    name,
    description: '',
    short_description: `${name} keep the peace.`,
    home_region: '',
    violence_level: 2,
    tags: [],
    goals: [],
    assets: [],
    relations: {},
    reputation_tiers: [{ threshold: 40, label: 'Trusted', perks: [], penalties: [] }],
    image_id: null,
    ...overrides,
  }) as Schemas['Faction']

let factions: Schemas['Faction'][] = []
let sent: { method: string; url: string; body: unknown }[] = []

const record = async (request: Request) => {
  const body = request.method === 'DELETE' ? null : await request.json()
  sent.push({ method: request.method, url: new URL(request.url).pathname, body })
  return body
}

beforeEach(() => {
  factions = [faction('valley-wardens', 'Valley Wardens'), faction('river-guild', 'River Guild')]
  sent = []
  server.use(
    http.get(api('/campaigns/:id/factions'), () => HttpResponse.json(factions)),
    http.get(api('/campaigns/:id/player/standings'), () =>
      HttpResponse.json([
        { faction_id: 'valley-wardens', value: 45, tier: 'Trusted' },
        { faction_id: 'river-guild', value: 0, tier: '' },
      ]),
    ),
    http.put(api('/campaigns/:id/factions/:fid'), async ({ request }) => HttpResponse.json(await record(request))),
    http.post(api('/campaigns/:id/factions'), async ({ request }) => {
      const body = (await record(request)) as Schemas['Faction']
      factions = [...factions, body]
      return HttpResponse.json(body, { status: 201 })
    }),
    http.put(api('/campaigns/:id/player/factions/:fid/standing'), async ({ request }) => HttpResponse.json(await record(request))),
  )
})

// typing-heavy tests: in the full parallel run user-event alone takes several seconds
const LONG = { timeout: 20_000 }

describe('FactionsPage', () => {
  test('[FP-144] [FP-046] each faction shows the player’s standing and the tier the backend names', async () => {
    renderApp(PATH)
    const wardens = await screen.findByRole('article', { name: 'Valley Wardens' })
    expect(wardens).toHaveTextContent('Valley Wardens keep the peace.')
    expect(await within(wardens).findByText('Your standing: 45 (Trusted)')).toBeInTheDocument()
    expect(within(screen.getByRole('article', { name: 'River Guild' })).getByText('Your standing: 0')).toBeInTheDocument()
  })

  test('[FP-144] a faction is edited and saved; the standing is set on its own', LONG, async () => {
    renderApp(PATH)
    const wardens = await screen.findByRole('article', { name: 'Valley Wardens' })
    await userEvent.click(within(wardens).getByRole('button', { name: 'Edit Valley Wardens' }))
    const form = within(wardens).getByRole('group', { name: 'Valley Wardens' })
    await userEvent.click(within(form).getByRole('button', { name: 'Add relation' }))
    await userEvent.type(within(form).getByLabelText('Status of relation 1'), 'rivals')
    await userEvent.click(within(wardens).getByRole('button', { name: 'Save faction' }))
    await waitFor(() => expect(sent).toHaveLength(1))
    expect(sent[0]).toMatchObject({
      method: 'PUT',
      url: '/api/v1/campaigns/valley-days/factions/valley-wardens',
      body: { id: 'valley-wardens', relations: { 'river-guild': { status: 'rivals', notes: '' } } },
    })
    const standing = within(wardens).getByLabelText('Standing with Valley Wardens')
    await userEvent.clear(standing)
    await userEvent.type(standing, '-20')
    await userEvent.click(within(wardens).getByRole('button', { name: 'Set standing' }))
    await waitFor(() => expect(sent).toHaveLength(2))
    expect(sent[1]).toMatchObject({
      method: 'PUT',
      url: '/api/v1/campaigns/valley-days/player/factions/valley-wardens/standing',
      body: { value: -20 },
    })
  })

  test('[FP-144] a new faction is created; a refused one keeps the form with the field error', LONG, async () => {
    let refuse = true
    server.use(
      http.post(api('/campaigns/:id/factions'), async ({ request }) => {
        if (refuse) {
          refuse = false
          return HttpResponse.json(
            {
              type: 'about:blank',
              title: 'Validation failed',
              status: 422,
              code: 'validation_error',
              request_id: 'req-f',
              errors: [{ loc: ['body', 'name'], msg: 'String should have at least 1 character', type: 'string_too_short' }],
            },
            { status: 422 },
          )
        }
        const body = (await request.json()) as Schemas['Faction']
        factions = [...factions, body]
        return HttpResponse.json(body, { status: 201 })
      }),
    )
    renderApp(PATH)
    await userEvent.click(await screen.findByRole('button', { name: 'New faction' }))
    await userEvent.click(screen.getByRole('button', { name: 'Create faction' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Please check your input.')
    expect(screen.getByLabelText('Name of faction 1')).toHaveAttribute('aria-invalid', 'true')
    await userEvent.type(screen.getByLabelText('Name of faction 1'), 'Ash Circle')
    await userEvent.click(screen.getByRole('button', { name: 'Create faction' }))
    expect(await screen.findByRole('article', { name: 'Ash Circle' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Create faction' })).not.toBeInTheDocument()
  })

  test('[FP-144] a faction in use cannot be deleted; the dialog says why', async () => {
    server.use(
      http.delete(api('/campaigns/:id/factions/:fid'), () =>
        HttpResponse.json(
          { type: 'about:blank', title: 'Invalid action', status: 422, code: 'invalid_action', detail: 'invariant_violation: actor old-tam: unknown faction', request_id: 'req-d' },
          { status: 422 },
        ),
      ),
    )
    renderApp(PATH)
    const guild = await screen.findByRole('article', { name: 'River Guild' })
    await userEvent.click(within(guild).getByRole('button', { name: 'Delete River Guild' }))
    const dialog = screen.getByRole('dialog', { name: 'Delete “River Guild”?' })
    await userEvent.click(within(dialog).getByRole('button', { name: 'Delete faction' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Characters, places or other factions still refer to it.')
  })

  test('[FP-144] no factions yet', async () => {
    server.use(http.get(api('/campaigns/:id/factions'), () => HttpResponse.json([])))
    renderApp(PATH)
    expect(await screen.findByText('No factions yet.')).toBeInTheDocument()
  })

  test('[FP-144] a failed list shows its request id', async () => {
    server.use(http.get(api('/campaigns/:id/factions'), () => problem(500, 'internal_error', 'req-fl')))
    renderApp(PATH)
    expect(await screen.findByRole('alert')).toHaveTextContent('Request ID: req-fl')
  })
})
