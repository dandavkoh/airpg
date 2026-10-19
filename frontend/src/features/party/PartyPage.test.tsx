import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { beforeEach, describe, expect, test } from 'vitest'
import type { components } from '../../api/schema'
import { api, problem, renderApp, scene, server } from '../../test/renderApp'

type Schemas = components['schemas']
const PATH = '/campaigns/valley-days/party'

const tam = { id: 'old-tam', name: 'Old Tam', short_description: 'A retired guard.', class_name: 'Guard', race: 'Human', level: 3, health: 18, attributes: {} }
const hedda = { id: 'hedda-brook', name: 'Hedda Brook', short_description: 'A farmer.', health: 10, level: 1, attributes: {} }

let party: unknown[] = []
let calls: string[] = []

beforeEach(() => {
  party = [tam]
  calls = []
  server.use(
    http.get(api('/campaigns/:id/party'), () => HttpResponse.json(party)),
    http.get(api('/campaigns/:id/scene'), () =>
      HttpResponse.json(scene({ present: [tam, hedda], max_health: { player: 30, 'old-tam': 24, 'hedda-brook': 20 } } as unknown as Partial<Schemas['SceneView']>)),
    ),
    http.post(api('/campaigns/:id/party'), async ({ request }) => {
      const { actor_id } = (await request.json()) as { actor_id: string }
      calls.push(`join ${actor_id}`)
      party = [...party, hedda]
      return HttpResponse.json(party)
    }),
    http.delete(api('/campaigns/:id/party/:actorId'), ({ params }) => {
      calls.push(`leave ${String(params.actorId)}`)
      party = party.filter((member) => (member as { id: string }).id !== params.actorId)
      return HttpResponse.json(party)
    }),
  )
})

describe('PartyPage', () => {
  test('[FP-142] members show who they are, their health and a way to their sheet', async () => {
    renderApp(PATH)
    const card = await screen.findByRole('article', { name: 'Old Tam' })
    expect(card).toHaveTextContent('Level 3')
    expect(card).toHaveTextContent('Human · Guard')
    expect(await within(card).findByRole('meter', { name: 'Health of Old Tam' })).toHaveAttribute('aria-valuemax', '24')
    expect(within(card).getByRole('link', { name: 'Character sheet of Old Tam' })).toHaveAttribute(
      'href',
      '/campaigns/valley-days/characters/old-tam',
    )
  })

  test('[FP-142] [FP-041] someone here is invited, members are dismissed', async () => {
    renderApp(PATH)
    await userEvent.click(await screen.findByRole('button', { name: 'Invite Hedda Brook to the party' }))
    expect(screen.queryByRole('button', { name: 'Invite Old Tam to the party' })).not.toBeInTheDocument()
    await waitFor(() => expect(calls).toEqual(['join hedda-brook']))
    expect(await screen.findByRole('article', { name: 'Hedda Brook' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Dismiss Old Tam from the party' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Dismiss Hedda Brook from the party' }))
    await waitFor(() => expect(calls).toEqual(['join hedda-brook', 'leave old-tam', 'leave hedda-brook']))
    expect(await screen.findByText('Nobody travels with you.')).toBeInTheDocument()
  })

  test('[FP-142] a refused invitation says why', async () => {
    server.use(
      http.post(api('/campaigns/:id/party'), () =>
        HttpResponse.json(
          { type: 'about:blank', title: 'Invalid action', status: 422, code: 'invalid_action', detail: 'not_here: Hedda is elsewhere', request_id: 'req-p' },
          { status: 422 },
        ),
      ),
    )
    renderApp(PATH)
    await userEvent.click(await screen.findByRole('button', { name: 'Invite Hedda Brook to the party' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('That action is not possible.')
  })

  test('[FP-142] a failed party list shows its request id', async () => {
    server.use(http.get(api('/campaigns/:id/party'), () => problem(500, 'internal_error', 'req-party')))
    renderApp(PATH)
    expect(await screen.findByRole('alert')).toHaveTextContent('Request ID: req-party')
  })
})
