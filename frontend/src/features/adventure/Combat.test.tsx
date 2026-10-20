import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { beforeEach, describe, expect, test } from 'vitest'
import type { components } from '../../api/schema'
import type { TurnRecord } from '../../api/sse'
import { installFakeEventSource, latestStream } from '../../test/FakeEventSource'
import { api, historyEntry, renderApp, scene, server } from '../../test/renderApp'

type Schemas = components['schemas']
const PATH = '/campaigns/valley-days'
const NARRATION = 'You swing at the wolf.'
const NPC_PROSE = 'The wolf snaps back.'

const wolf = { id: 'grey-wolf', name: 'Grey Wolf', short_description: 'Hungry.', health: 4, is_hostile: true, attributes: {} }

// numbers no client could derive: the card must show them as sent
const outcome = (overrides: Partial<Schemas['AttackOutcome']> = {}): Schemas['AttackOutcome'] => ({
  attacker_id: 'player',
  target_id: 'grey-wolf',
  weapon_id: null,
  area: false,
  position: null,
  circumstances_dropped: false,
  result: { die: 17, hit_total: 26, hit_dc: 14, defense: 3, hit: true, hit_degree: 1.5, damage: 6, remaining_health: 4, defeated: false },
  ...overrides,
})

const record = (): TurnRecord =>
  ({
    id: 't1',
    number: 1,
    text: 'I attack the wolf.',
    status: 'completed',
    created_at: '2026-10-19T10:00:00Z',
    narration: NARRATION,
    entry_id: 'h3',
    applied: [],
    rejected: [],
    notes: [],
    events: [],
    upkeep: [],
    ai_calls: [],
    attacks: [outcome()],
    npc_turns: {
      actions: [{ actor_id: 'grey-wolf', action: 'Bites.' }],
      attacks: [
        outcome({
          attacker_id: 'grey-wolf',
          target_id: 'player',
          result: { die: 3, hit_total: 8, hit_dc: 15, defense: 2, hit: false, hit_degree: -0.5, damage: 0, remaining_health: 12, defeated: false },
        }),
      ],
      prose: NPC_PROSE,
      entry_id: 'h4',
      applied: [],
      rejected: [],
      notes: [],
    },
  }) as unknown as TurnRecord

let afterTurn = false
let posted = 0

beforeEach(() => {
  afterTurn = false
  posted = 0
  sessionStorage.clear()
  installFakeEventSource()
  server.use(
    http.get(api('/campaigns/:id/scene'), () =>
      HttpResponse.json(
        scene({
          present: [wolf],
          in_combat: true,
          max_health: { player: 20, 'grey-wolf': 10 },
          player: { id: 'player', name: 'Ash', health: 12, attributes: {} },
        } as unknown as Partial<Schemas['SceneView']>),
      ),
    ),
    http.get(api('/campaigns/:id/history'), () =>
      HttpResponse.json(
        afterTurn
          ? [
              historyEntry(),
              historyEntry({ id: 'h2', role: 'user', kind: 'player-input', content: 'I attack the wolf.' }),
              historyEntry({ id: 'h3', role: 'assistant', kind: 'player-action', content: NARRATION }),
              historyEntry({ id: 'h4', role: 'assistant', kind: 'npc-turn', content: NPC_PROSE }),
            ]
          : [historyEntry()],
      ),
    ),
    http.post(api('/campaigns/:id/turns'), async ({ request }) => {
      const body = (await request.json()) as Schemas['TurnRequest']
      posted += 1
      return HttpResponse.json({ ...record(), id: body.client_turn_id, status: 'running' }, { status: 202 })
    }),
    http.get(api('/campaigns/:id/turns/:tid'), () => {
      afterTurn = true
      return HttpResponse.json(record())
    }),
  )
})

async function fight() {
  renderApp(PATH)
  await userEvent.type(await screen.findByRole('textbox', { name: 'Your action' }), 'I attack the wolf.{Enter}')
  await waitFor(() => expect(posted).toBe(1))
  act(() => latestStream().emit('turn_completed', { turn: record() }))
}

describe('Combat', () => {
  test('[FP-095] an attack card shows attacker, target and every number of the answer unchanged', async () => {
    await fight()
    const card = await screen.findByRole('region', { name: 'Attack: Ash against Grey Wolf' })
    expect(within(card).getByTestId('attack-die')).toHaveTextContent('17')
    expect(card).toHaveTextContent('Hit total26')
    expect(card).toHaveTextContent('To hit14')
    expect(card).toHaveTextContent('Defense3')
    expect(card).toHaveTextContent('Hit')
    expect(card).toHaveTextContent('Damage6')
    expect(card).toHaveTextContent('Health left4')
  })

  test('[FP-096] the NPC turn follows in the story with its own attack card; a miss says so', async () => {
    await fight()
    const npcTurn = await screen.findByRole('region', { name: 'The others act' })
    expect(npcTurn).toHaveTextContent(NPC_PROSE)
    const card = screen.getByRole('region', { name: 'Attack: Grey Wolf against Ash' })
    expect(card).toHaveTextContent('Miss')
    expect(card).not.toHaveTextContent('Damage')
  })

  test('[FP-095] a defeated target and an area attack are named', async () => {
    server.use(
      http.get(api('/campaigns/:id/turns/:tid'), () => {
        afterTurn = true
        return HttpResponse.json({
          ...record(),
          attacks: [
            outcome({
              area: true,
              position: 'edge',
              result: { die: 20, hit_total: 30, hit_dc: 14, defense: 3, hit: true, hit_degree: 3, damage: 10, remaining_health: 0, defeated: true },
            }),
          ],
          npc_turns: null,
        })
      }),
    )
    renderApp(PATH)
    await userEvent.type(await screen.findByRole('textbox', { name: 'Your action' }), 'I throw the bomb.{Enter}')
    await waitFor(() => expect(posted).toBe(1))
    act(() => latestStream().emit('turn_completed', { turn: { ...record(), npc_turns: null } }))
    const card = await screen.findByRole('region', { name: 'Attack: Ash against Grey Wolf' })
    expect(card).toHaveTextContent('Area attack, at the edge')
    expect(card).toHaveTextContent('Defeated')
  })

  test('[FP-097] [FP-095] in combat the scene says so and shows health bars with the maximum from the backend', async () => {
    renderApp(PATH)
    const area = await screen.findByRole('complementary', { name: 'Scene' })
    expect(await within(area).findByText('In combat')).toBeInTheDocument()
    const wolfHealth = within(area).getByRole('meter', { name: 'Health of Grey Wolf' })
    expect(wolfHealth).toHaveAttribute('aria-valuenow', '4')
    expect(wolfHealth).toHaveAttribute('aria-valuemax', '10')
    expect(within(area).getByText('4 / 10')).toBeInTheDocument()
    expect(within(area).getByRole('meter', { name: 'Your health' })).toHaveAttribute('aria-valuemax', '20')
  })

  test('[FP-097] outside a fight there is no combat notice', async () => {
    server.use(
      http.get(api('/campaigns/:id/scene'), () =>
        HttpResponse.json(scene({ in_combat: false, max_health: { player: 20, 'hedda-brook': 18 } } as unknown as Partial<Schemas['SceneView']>)),
      ),
    )
    renderApp(PATH)
    const area = await screen.findByRole('complementary', { name: 'Scene' })
    await within(area).findByRole('meter', { name: 'Health of Hedda Brook' })
    expect(within(area).queryByText('In combat')).not.toBeInTheDocument()
  })
})
