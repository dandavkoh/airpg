import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { describe, expect, test } from 'vitest'
import { api, problem, renderApp, server, sheet, thing } from '../../test/renderApp'

const PATH = '/campaigns/valley-days/character'

const refused = (code: string) =>
  HttpResponse.json(
    { title: 'Invalid action', status: 422, code: 'invalid_action', detail: `${code}: no`, request_id: 'req-7' },
    { status: 422 },
  )

describe('character sheet', () => {
  test('[FP-080] an item shows its rarity as colour, glyph and text, and its scaled bonuses', async () => {
    server.use(
      http.get(api('/campaigns/:id/player/sheet'), () =>
        HttpResponse.json(
          sheet({
            inventory: [
              {
                thing: thing({ id: 'blade', name: 'Fine Blade', rarity: 'Rare', gear_slot: 'hands', attribute_bonuses: { strength: 8, luck: -2 } }),
                count: 1,
                slots: [],
              },
              { thing: thing({ id: 'odd', name: 'Odd Stone', rarity: 'Homebrew', gear_slot: null }), count: 1, slots: [] },
            ],
          } as unknown as Parameters<typeof sheet>[0]),
        ),
      ),
    )
    renderApp(PATH)
    const blade = await screen.findByRole('group', { name: 'Fine Blade (1)' })
    expect(within(blade).getByText('Rare')).toHaveClass('text-rarity-rare')
    expect(within(blade).getByText('Fine Blade', { exact: false })).toHaveClass('text-rarity-rare')
    expect(blade).toHaveTextContent('Bonuses: Strength +8, luck −2') // label from the sheet, else the id
    expect(within(screen.getByRole('group', { name: 'Odd Stone (1)' })).getByText('Homebrew')).toBeInTheDocument()
  })

  test('[FP-141] shows health, experience, needs and status exactly as the backend derived them', async () => {
    renderApp(PATH)
    expect(await screen.findByRole('heading', { name: 'Ash', level: 1 })).toBeInTheDocument()
    expect(screen.getByText('Human · Ranger').closest('p')).toHaveTextContent('Level 2 · Human · Ranger')
    expect(screen.getByRole('meter', { name: 'Health' })).toHaveAttribute('aria-valuetext', '12 / 30')
    expect(screen.getByRole('meter', { name: 'Experience to the next level' })).toHaveAttribute(
      'aria-valuetext',
      '40 / 100',
    )
    expect(screen.getByRole('meter', { name: 'Food' })).toHaveAttribute('aria-valuetext', 'Peckish (641 / 1,000)')
    const status = screen.getByRole('region', { name: 'Status' })
    expect(status).toHaveTextContent('Blessed')
    expect(status).toHaveTextContent('90 minutes left')
    expect(screen.getByRole('region', { name: 'Abilities' })).toHaveTextContent('Trail Sense')
  })

  test('[FP-141] a failed sheet shows its error with the request id and a retry', async () => {
    let calls = 0
    server.use(
      http.get(api('/campaigns/:id/player/sheet'), () => {
        calls += 1
        return calls === 1 ? problem(500, 'internal_error', 'req-9') : HttpResponse.json(sheet())
      }),
    )
    renderApp(PATH)
    expect(await screen.findByText('Request ID: req-9')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('heading', { name: 'Ash', level: 1 })).toBeInTheDocument()
  })

  test('[FP-031] the breakdown names the base, every modifier with its source, and the total', async () => {
    renderApp(PATH)
    const strength = await screen.findByRole('row', { name: /Strength/ })
    expect(within(strength).getByRole('cell', { name: '15' })).toBeInTheDocument()
    expect(within(strength).getByRole('cell', { name: '+2' })).toBeInTheDocument()
    await userEvent.click(within(strength).getByRole('button', { name: 'How Strength comes about' }))
    const breakdown = await screen.findByRole('dialog', { name: 'How Strength comes about' })
    expect(breakdown).toHaveTextContent('Base12')
    expect(breakdown).toHaveTextContent('Walking Staffequipment +2')
    expect(breakdown).toHaveTextContent('Blessedeffect +1')
    expect(breakdown).toHaveTextContent('Total15')
    // a value without modifiers has nothing to break down
    const perception = screen.getByRole('row', { name: /Perception/ })
    expect(within(perception).queryByRole('button', { name: /comes about/ })).not.toBeInTheDocument()
  })

  test('[FP-033] a free skill point raises a skill; without one the button refuses', async () => {
    const raised: string[] = []
    let points = 1
    server.use(
      http.get(api('/campaigns/:id/player/sheet'), () =>
        HttpResponse.json(sheet({ points: { ...sheet().points, skill_remaining: points } })),
      ),
      http.post(api('/campaigns/:id/player/skills/:skill/increase'), ({ params }) => {
        raised.push(String(params.skill))
        points = 0
        return HttpResponse.json(sheet().player)
      }),
    )
    renderApp(PATH)
    expect(await screen.findByText('1 free skill point')).toBeInTheDocument()
    const raise = screen.getByRole('button', { name: 'Raise Perception' })
    await userEvent.click(raise)
    expect(await screen.findByText('0 free skill points')).toBeInTheDocument()
    expect(raise).toHaveAttribute('aria-disabled', 'true')
    await userEvent.click(raise)
    expect(raised).toEqual(['perception'])
  })
})

describe('equipment', () => {
  test('[FP-043] an item is worn by click; the backend picks the slot and the sheet shows it', async () => {
    const requests: unknown[] = []
    let worn = false
    server.use(
      http.get(api('/campaigns/:id/player/sheet'), () => {
        const base = sheet()
        if (!worn) return HttpResponse.json(base)
        return HttpResponse.json(
          sheet({
            gear: base.gear.map((s) => (s.id === 'head' ? { ...s, item_id: 'iron-helm' } : s)),
            inventory: base.inventory.map((line) => (line.thing.id === 'iron-helm' ? { ...line, slots: ['head'] } : line)),
          }),
        )
      }),
      http.post(api('/campaigns/:id/player/equip'), async ({ request }) => {
        requests.push(await request.json())
        worn = true
        return HttpResponse.json(sheet().player)
      }),
    )
    renderApp(PATH)
    await userEvent.click(await screen.findByRole('button', { name: 'Wear Iron Helm' }))
    expect(await screen.findByText('worn: Head')).toBeInTheDocument()
    expect(requests).toEqual([{ item_id: 'iron-helm', slot: null }])
    expect(within(screen.getByRole('region', { name: 'Worn' })).getByText('Iron Helm')).toBeInTheDocument()
    // things without a slot type cannot be worn at all
    expect(screen.queryByRole('button', { name: 'Wear Bread Loaf' })).not.toBeInTheDocument()
  })

  test('[FP-043] a refused slot says why and changes nothing', async () => {
    server.use(http.post(api('/campaigns/:id/player/equip'), () => refused('incompatible_slot')))
    renderApp(PATH)
    await userEvent.click(await screen.findByRole('button', { name: 'Wear Iron Helm' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Iron Helm does not fit that slot.')
    expect(screen.queryByText('worn: Head')).not.toBeInTheDocument()
  })

  test('[FP-043] with two slots of its type, the player may choose one', async () => {
    const requests: unknown[] = []
    server.use(
      http.post(api('/campaigns/:id/player/equip'), async ({ request }) => {
        requests.push(await request.json())
        return HttpResponse.json(sheet().player)
      }),
      http.get(api('/campaigns/:id/player/sheet'), () => {
        return HttpResponse.json(
          sheet({
            gear: sheet().gear.map((s) => ({ ...s, item_id: null })),
            inventory: sheet().inventory.map((line) => ({ ...line, slots: [] })),
          }),
        )
      }),
    )
    renderApp(PATH)
    await userEvent.selectOptions(await screen.findByLabelText('Slot'), 'Left hand')
    await userEvent.click(screen.getByRole('button', { name: 'Wear Walking Staff' }))
    await waitFor(() => expect(requests).toEqual([{ item_id: 'walking-staff', slot: 'left-hand' }]))
  })

  test('[FP-043] a worn item is taken off with the keyboard alone', async () => {
    const requests: unknown[] = []
    server.use(
      http.post(api('/campaigns/:id/player/unequip'), async ({ request }) => {
        requests.push(await request.json())
        return HttpResponse.json(sheet().player)
      }),
    )
    renderApp(PATH)
    const takeOff = await screen.findByRole('button', { name: 'Take off Walking Staff' })
    takeOff.focus()
    await userEvent.keyboard('{Enter}')
    await waitFor(() => expect(requests).toEqual([{ item_id: 'walking-staff' }]))
  })

  test('[FP-042] an empty pack says so', async () => {
    server.use(
      http.get(api('/campaigns/:id/player/sheet'), () =>
        HttpResponse.json(sheet({ inventory: [], gear: sheet().gear.map((s) => ({ ...s, item_id: null })) })),
      ),
    )
    renderApp(PATH)
    expect(await screen.findByText('You carry nothing.')).toBeInTheDocument()
    expect(screen.getByText('7 coins')).toBeInTheDocument()
  })
})

describe('NPC view', () => {
  const npcSheet = () =>
    sheet({
      player: {
        ...sheet().player,
        id: 'hedda-brook',
        name: 'Hedda Brook',
        is_npc: true,
        description: 'A farmer with flour on her sleeves.',
        faction_id: 'valley-wardens',
        personality: { goals: ['Find the lost lamb'] },
        important_memories: ['Ash helped with the cart.'],
        abilities: [],
      },
      feelings: [{ kind: 'platonic', value: 60, min: -200, max: 200, label: 'friend (+4 to relevant circumstance modifier)' }],
    } as unknown as Parameters<typeof sheet>[0])

  test('[FP-142] another character’s sheet shows the backend’s values read-only, with feelings, goals and memories', async () => {
    server.use(
      http.get(api('/campaigns/:id/actors/:actorId/sheet'), ({ params }) =>
        params.actorId === 'hedda-brook' ? HttpResponse.json(npcSheet()) : problem(404, 'not_found'),
      ),
      http.get(api('/campaigns/:id/factions'), () => HttpResponse.json([{ id: 'valley-wardens', name: 'Valley Wardens' }])),
    )
    renderApp('/campaigns/valley-days/characters/hedda-brook')
    expect(await screen.findByRole('heading', { level: 1, name: 'Hedda Brook' })).toBeInTheDocument()
    expect(screen.getByText('A farmer with flour on her sleeves.')).toBeInTheDocument()
    expect(await screen.findByText('Valley Wardens')).toBeInTheDocument()
    // goals and memories start folded and open on their summary
    const goals = screen.getByText('Find the lost lamb').closest('details')
    const memories = screen.getByText('Ash helped with the cart.').closest('details')
    expect(goals).not.toHaveAttribute('open')
    expect(memories).not.toHaveAttribute('open')
    await userEvent.click(screen.getByText(/Remembers \(1\)/))
    expect(memories).toHaveAttribute('open')
    const feeling = screen.getByRole('meter', { name: 'Friendship' })
    expect(feeling).toHaveAttribute('aria-valuenow', '60')
    expect(screen.getByText('friend (+4 to relevant circumstance modifier)')).toBeInTheDocument()
    expect(screen.getByRole('meter', { name: 'Health' })).toHaveAttribute('aria-valuemax', '30')
    // read-only: no skill points, no wearing, no level-up hint
    expect(screen.queryByRole('button', { name: /^Raise / })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Wear / })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Take off / })).not.toBeInTheDocument()
  })

  test('[FP-142] an unknown or hidden character is not found', async () => {
    server.use(http.get(api('/campaigns/:id/actors/:actorId/sheet'), () => problem(404, 'not_found', 'req-npc')))
    renderApp('/campaigns/valley-days/characters/nobody')
    expect(await screen.findByRole('alert')).toHaveTextContent('Not found.')
  })
})

describe('inventory actions', () => {
  const twoBreads = () =>
    sheet({
      player: { ...sheet().player, location_id: 'village-green' },
      inventory: [
        ...sheet().inventory,
        { thing: thing({ id: 'bread-2', name: 'Bread Loaf', gear_slot: null, description: '' }), count: 1, slots: [] },
        { thing: thing({ id: 'satchel', name: 'Satchel', gear_slot: null, is_container: true, is_salvageable: true }), count: 1, slots: [] },
      ],
    } as unknown as Parameters<typeof sheet>[0])

  const record = (sent: { url: string; body: unknown }[]) => async ({ request }: { request: Request }) => {
    sent.push({ url: new URL(request.url).pathname, body: await request.json() })
    return HttpResponse.json({})
  }

  test('[FP-081] part of a stack is dropped here or given to someone present', async () => {
    const sent: { url: string; body: unknown }[] = []
    server.use(
      http.get(api('/campaigns/:id/player/sheet'), () => HttpResponse.json(twoBreads())),
      http.post(api('/campaigns/:id/things/:tid/move'), record(sent)),
    )
    renderApp(PATH)
    const bread = await screen.findByRole('group', { name: 'Bread Loaf (2)' })
    const amount = within(bread).getByLabelText('Amount')
    await userEvent.clear(amount)
    await userEvent.type(amount, '1')
    await userEvent.click(within(bread).getByRole('button', { name: 'Drop' }))
    await waitFor(() => expect(sent).toHaveLength(1))
    expect(sent[0]).toEqual({ url: '/api/v1/campaigns/valley-days/things/bread/move', body: { target: { kind: 'location', id: 'village-green' }, count: 1 } })
    await userEvent.selectOptions(within(bread).getByLabelText('Give to'), 'Hedda Brook')
    await userEvent.click(within(bread).getByRole('button', { name: 'Give' }))
    await waitFor(() => expect(sent).toHaveLength(2))
    expect(sent[1]?.body).toEqual({ target: { kind: 'actor', id: 'hedda-brook' }, count: 1 }) // the amount applies to every action
  })

  test('[FP-081] a stack is split, and stacks of the same thing are merged', async () => {
    const sent: { url: string; body: unknown }[] = []
    server.use(
      http.get(api('/campaigns/:id/player/sheet'), () => HttpResponse.json(twoBreads())),
      http.post(api('/campaigns/:id/things/:tid/split'), record(sent)),
      http.post(api('/campaigns/:id/things/merge'), record(sent)),
    )
    renderApp(PATH)
    const bread = await screen.findByRole('group', { name: 'Bread Loaf (2)' })
    const amount = within(bread).getByLabelText('Amount')
    await userEvent.clear(amount)
    await userEvent.type(amount, '1')
    await userEvent.click(within(bread).getByRole('button', { name: 'Split off' }))
    await waitFor(() => expect(sent).toEqual([{ url: '/api/v1/campaigns/valley-days/things/bread/split', body: { count: 1 } }]))
    await userEvent.click(within(bread).getByRole('button', { name: 'Merge stacks' }))
    await waitFor(() => expect(sent[1]).toEqual({ url: '/api/v1/campaigns/valley-days/things/merge', body: { keep_id: 'bread', merge_ids: ['bread-2'] } }))
    expect(within(screen.getByRole('group', { name: 'Iron Helm (1)' })).queryByRole('button', { name: 'Merge stacks' })).not.toBeInTheDocument()
  })

  test('[FP-082] [FP-083] a carried container opens its dialog; salvaging opens the crafting dialog', async () => {
    server.use(
      http.get(api('/campaigns/:id/player/sheet'), () => HttpResponse.json(twoBreads())),
      http.get(api('/campaigns/:id/things/satchel'), () => HttpResponse.json({ thing: thing({ id: 'satchel', name: 'Satchel', is_container: true }), contents: [] })),
    )
    const { router } = renderApp(PATH)
    const satchel = await screen.findByRole('group', { name: 'Satchel (1)' })
    await userEvent.click(within(satchel).getByRole('button', { name: 'Open' }))
    expect(await screen.findByRole('dialog', { name: 'Satchel' })).toBeInTheDocument()
    expect(router.state.location.search).toBe('?container=satchel')
    await userEvent.keyboard('{Escape}')
    await userEvent.click(within(satchel).getByRole('button', { name: 'Salvage' }))
    expect(await screen.findByRole('dialog', { name: 'Crafting' })).toBeInTheDocument()
    expect(router.state.location.search).toBe('?craft=salvage&target=satchel')
  })
})

test('[FP-034] known abilities are grouped by type on the sheet', async () => {
  server.use(
    http.get(api('/campaigns/:id/player/sheet'), () =>
      HttpResponse.json(
        sheet({
          player: {
            ...sheet().player,
            abilities: [
              { name: 'Trail Sense', description: 'Finds paths.', short_description: '', type: 'Passive' },
              { name: 'Quick Draw', description: 'Draws fast.', short_description: '', type: 'Active' },
            ],
          },
        } as unknown as Parameters<typeof sheet>[0]),
      ),
    ),
  )
  renderApp(PATH)
  const panel = await screen.findByRole('region', { name: 'Abilities' })
  const groups = within(panel).getAllByRole('heading', { level: 3 }).map((h) => h.textContent)
  expect(groups).toEqual(['Active', 'Passive'])
  expect(within(panel).getByRole('list', { name: 'Active' })).toHaveTextContent('Quick Draw')
})

test('[FP-034] an ability is edited in a dialog: name, type and texts go to the backend', async () => {
  const sent: unknown[] = []
  server.use(
    http.put(api('/campaigns/:id/player/abilities'), async ({ request }) => {
      sent.push(await request.json())
      return HttpResponse.json(sheet().player)
    }),
  )
  renderApp(PATH)
  await userEvent.click(await screen.findByRole('button', { name: 'Edit Trail Sense' }))
  const dialog = await screen.findByRole('dialog', { name: 'Edit Trail Sense' })
  expect(dialog).toHaveTextContent('Abilities have no level of their own: they grow with you.')
  const name = within(dialog).getByRole('textbox', { name: 'Name' })
  await userEvent.clear(name)
  await userEvent.type(name, 'Pathfinder')
  await userEvent.selectOptions(within(dialog).getByRole('combobox', { name: 'Type' }), 'Active')
  await userEvent.type(within(dialog).getByRole('textbox', { name: 'In short' }), 'Never lost.')
  await userEvent.click(within(dialog).getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  expect(sent).toEqual([
    {
      name: 'Trail Sense',
      ability: { name: 'Pathfinder', description: 'Finds paths.', short_description: 'Never lost.', type: 'Active' },
    },
  ])
})

test('[FP-034] a name another ability has is refused in the dialog, which stays open', async () => {
  server.use(http.put(api('/campaigns/:id/player/abilities'), () => refused('duplicate')))
  renderApp(PATH)
  await userEvent.click(await screen.findByRole('button', { name: 'Edit Trail Sense' }))
  const dialog = await screen.findByRole('dialog', { name: 'Edit Trail Sense' })
  await userEvent.click(within(dialog).getByRole('button', { name: 'Save' }))
  expect(await within(dialog).findByRole('alert')).toHaveTextContent('You already know an ability with this name.')
})

test('[FP-034] another character\'s sheet shows abilities without an edit button', async () => {
  const hedda = { ...sheet().player, id: 'hedda-brook', name: 'Hedda Brook', is_npc: true }
  server.use(http.get(api('/campaigns/:id/actors/:actorId/sheet'), () => HttpResponse.json(sheet({ player: hedda }))))
  renderApp('/campaigns/valley-days/characters/hedda-brook')
  const panel = await screen.findByRole('region', { name: 'Abilities' })
  expect(within(panel).getByText('Trail Sense')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /^Edit / })).not.toBeInTheDocument()
})

describe('carrying capacity', () => {
  test('the load shows carried weight against the capacity from the backend, and overloaded', async () => {
    server.use(
      http.get(api('/campaigns/:id/player/sheet'), () =>
        HttpResponse.json(sheet({ load: { carried: 61.25, capacity: 55, overloaded: true } } as unknown as Parameters<typeof sheet>[0])),
      ),
    )
    renderApp(PATH)
    const meter = await screen.findByRole('meter', { name: 'Load' })
    expect(meter).toHaveAttribute('aria-valuenow', '61.25')
    expect(screen.getByText('Overloaded: 61.3 kg of 55 kg')).toBeInTheDocument()
  })
})
