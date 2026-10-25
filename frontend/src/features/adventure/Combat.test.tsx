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
  dice: [17],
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

  test('[FP-097] the scene shows the initiative order with the round, the player marked and the surprised', async () => {
    server.use(
      http.get(api('/campaigns/:id/scene'), () =>
        HttpResponse.json(
          scene({
            present: [wolf],
            in_combat: true,
            combat: {
              round: 2,
              order: [
                { actor_id: 'grey-wolf', initiative: 19, dice: [17], modifier: 2, score: 14, surprised: true },
                { actor_id: 'player', initiative: 12, dice: [12], modifier: 0, score: 10 },
              ],
              readied: { trigger: 'when the wolf charges', attacks: [{ attacker_id: 'player', targets: [{ target_id: 'grey-wolf' }] }] },
            },
            max_health: { player: 20, 'grey-wolf': 10 },
            player: { id: 'player', name: 'Ash', health: 12, attributes: {} },
          } as unknown as Partial<Schemas['SceneView']>),
        ),
      ),
    )
    renderApp(PATH)
    const order = await screen.findByRole('region', { name: 'Initiative order' })
    expect(order).toHaveTextContent('Round 2')
    const [first, second] = within(order).getAllByRole('listitem')
    expect(first).toHaveTextContent('19Grey WolfSurprised')
    expect(second).toHaveTextContent('12Ash (you)')
    expect(second).toHaveAttribute('aria-current', 'step')
    expect(order).toHaveTextContent('Readied: when the wolf charges')
  })

  test('[FP-097] an ambush shows stealth against passive perception and the blow with advantage', async () => {
    const ambushed = {
      ...record(),
      attacks: [outcome({ edge: 'advantage', dice: [17, 4] })],
      initiative: {
        order: [
          { actor_id: 'player', initiative: 22, dice: [20], modifier: 2, score: 14 },
          { actor_id: 'grey-wolf', initiative: 5, dice: [6], modifier: -1, score: 8, surprised: true },
        ],
        ambush: {
          by_player: true,
          stealth: [{ actor_id: 'player', die: 15, total: 19 }],
          notices: [{ actor_id: 'grey-wolf', passive_perception: 11, surprised: true }],
        },
      },
    }
    server.use(
      http.get(api('/campaigns/:id/turns/:tid'), () => {
        afterTurn = true
        return HttpResponse.json(ambushed)
      }),
    )
    await fight()
    const card = await screen.findByRole('region', { name: 'Ambush!' })
    expect(card).toHaveTextContent('Ash sneaks: d20 15, stealth 19')
    expect(card).toHaveTextContent('Grey Wolf is caught off guard (passive perception 11)')
    expect(card).toHaveTextContent('d20 6 − 1')
    const blow = screen.getByRole('region', { name: 'Attack: Ash against Grey Wolf' })
    expect(within(blow).getByTestId('attack-dice')).toHaveTextContent('Dice 17 / 4')
    expect(blow).toHaveTextContent('Advantage')
  })

  test('[FP-097] when the enemies are faster the action waits and is back in the input', async () => {
    const outpaced = {
      ...record(),
      outpaced: true,
      narration: '',
      entry_id: null,
      attacks: [],
      initiative: {
        order: [
          { actor_id: 'grey-wolf', initiative: 21, dice: [18], modifier: 3, score: 16 },
          { actor_id: 'player', initiative: 9, dice: [9], modifier: 0, score: 10 },
        ],
        ambush: null,
      },
    }
    server.use(
      http.get(api('/campaigns/:id/turns/:tid'), () => {
        afterTurn = true
        return HttpResponse.json(outpaced)
      }),
      http.get(api('/campaigns/:id/history'), () =>
        HttpResponse.json(
          afterTurn
            ? [historyEntry(), historyEntry({ id: 'h4', role: 'assistant', kind: 'npc-turn', content: NPC_PROSE })]
            : [historyEntry()],
        ),
      ),
    )
    renderApp(PATH)
    const input = await screen.findByRole('textbox', { name: 'Your action' })
    await userEvent.type(input, 'I attack the wolf.{Enter}')
    await waitFor(() => expect(posted).toBe(1))
    act(() => latestStream().emit('turn_completed', { turn: outpaced }))
    const card = await screen.findByRole('region', { name: 'Roll for initiative!' })
    expect(within(card).getByRole('status')).toHaveTextContent('They are faster')
    await waitFor(() => expect(screen.getByRole('textbox', { name: 'Your action' })).toHaveValue('I attack the wolf.'))
  })
})
