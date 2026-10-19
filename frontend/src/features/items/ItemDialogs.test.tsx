import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { beforeEach, describe, expect, test } from 'vitest'
import type { components } from '../../api/schema'
import { api, problem, renderApp, scene, server, sheet, thing } from '../../test/renderApp'

type Schemas = components['schemas']
const BASE = '/campaigns/valley-days'

const chest = thing({ id: 'oak-chest', name: 'Oak Chest', kind: 'scenery', gear_slot: null, is_container: true, requires_check_to_open: true })
const bench = thing({ id: 'workbench', name: 'Workbench', kind: 'scenery', gear_slot: null, is_crafting_station: true })
const coin = thing({ id: 'silver-coin', name: 'Silver Coin', gear_slot: null })

const checkResult = (die: number, degree: Schemas['Degree']): Schemas['CheckResult'] => ({
  difficulty: 'medium',
  dc: 15,
  die,
  skill: 2,
  attribute_bonus: 1,
  circumstance: 0,
  total: die + 3,
  margin: die + 3 - 15,
  degree,
})

// typing-heavy tests: in the full parallel run user-event alone takes several seconds
const LONG = { timeout: 20_000 }

let sent: { url: string; body: unknown }[] = []
const record = async (request: Request) => {
  const text = await request.text()
  const body: unknown = text ? JSON.parse(text) : null
  sent.push({ url: new URL(request.url).pathname, body })
  return body
}

beforeEach(() => {
  sent = []
  server.use(
    http.get(api('/campaigns/:id/scene'), () =>
      HttpResponse.json(
        scene({
          things: [
            { thing: chest, count: 1 },
            { thing: bench, count: 1 },
          ],
        } as unknown as Partial<Schemas['SceneView']>),
      ),
    ),
  )
})

describe('Container dialog', () => {
  test('[FP-082] a locked container asks how; a failed roll keeps it shut, a good one opens it', LONG, async () => {
    let attempts = 0
    let opened = false
    server.use(
      http.get(api('/campaigns/:id/things/oak-chest'), () =>
        HttpResponse.json({
          thing: { ...chest, requires_check_to_open: !opened },
          contents: opened ? [{ thing: coin, count: 3 }] : [],
        }),
      ),
      http.post(api('/campaigns/:id/things/oak-chest/open'), async ({ request }) => {
        await record(request)
        attempts += 1
        if (attempts === 1) return HttpResponse.json({ opened: false, reason: 'The lock holds.', roll: checkResult(4, 'failure'), content_ids: [] })
        opened = true
        return HttpResponse.json({ opened: true, reason: 'The lid springs open.', roll: checkResult(18, 'success'), content_ids: ['silver-coin'] })
      }),
      http.post(api('/campaigns/:id/things/silver-coin/move'), async ({ request }) => {
        await record(request)
        return HttpResponse.json(scene())
      }),
    )
    renderApp(`${BASE}?container=oak-chest`)
    const dialog = await screen.findByRole('dialog', { name: 'Oak Chest' })
    expect(await within(dialog).findByText('It is locked.')).toBeInTheDocument()
    await userEvent.type(within(dialog).getByLabelText('How do you try to open it?'), 'I pick the lock.')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Try to open' }))
    expect(await within(dialog).findByText('The lock holds.')).toBeInTheDocument()
    expect(within(dialog).getByTestId('roll-die')).toHaveTextContent('4')
    expect(sent[0]?.body).toEqual({ action: 'I pick the lock.' })

    await userEvent.click(within(dialog).getByRole('button', { name: 'Try to open' }))
    expect(await within(dialog).findByText('The lid springs open.')).toBeInTheDocument()
    const contents = await within(dialog).findByRole('region', { name: 'Inside Oak Chest' })
    await userEvent.click(await within(contents).findByRole('button', { name: 'Take Silver Coin' }))
    await waitFor(() =>
      expect(sent.at(-1)).toEqual({
        url: '/api/v1/campaigns/valley-days/things/silver-coin/move',
        body: { target: { kind: 'actor', id: 'player' }, count: 3 },
      }),
    )
  })

  test('[FP-082] something carried goes into an open container; a refusal says why', async () => {
    server.use(
      http.get(api('/campaigns/:id/things/oak-chest'), () => HttpResponse.json({ thing: { ...chest, requires_check_to_open: false }, contents: [] })),
      http.post(api('/campaigns/:id/things/bread/move'), async ({ request }) => {
        await record(request)
        return HttpResponse.json(scene())
      }),
      http.post(api('/campaigns/:id/things/iron-helm/move'), () =>
        HttpResponse.json(
          { type: 'about:blank', title: 'Invalid action', status: 422, code: 'invalid_action', detail: 'closed: it has to be opened first', request_id: 'req-c' },
          { status: 422 },
        ),
      ),
    )
    renderApp(`${BASE}?container=oak-chest`)
    const dialog = await screen.findByRole('dialog', { name: 'Oak Chest' })
    expect(await within(dialog).findByText('It is empty.')).toBeInTheDocument()
    const carried = await within(dialog).findByRole('region', { name: 'You carry' })
    expect(within(carried).queryByRole('button', { name: 'Store Walking Staff' })).not.toBeInTheDocument() // worn
    await userEvent.click(within(carried).getByRole('button', { name: 'Store Bread Loaf' }))
    await waitFor(() =>
      expect(sent).toEqual([
        { url: '/api/v1/campaigns/valley-days/things/bread/move', body: { target: { kind: 'container', id: 'oak-chest' }, count: 2 } },
      ]),
    )
    await userEvent.click(within(carried).getByRole('button', { name: 'Store Iron Helm' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('It has to be opened first.')
  })
})

describe('Crafting dialog', () => {
  test('[FP-083] mode, station, inputs and intention go to the backend; the result shows roll, prose and what was made', LONG, async () => {
    let made = false
    server.use(
      http.post(api('/campaigns/:id/craft'), async ({ request }) => {
        await record(request)
        made = true
        return HttpResponse.json({
          mode: 'craft',
          plausible: true,
          reason: 'You have the tools.',
          roll: checkResult(14, 'success'),
          degree: 'success',
          consumed_ids: ['bread'],
          created_ids: ['bread-pudding'],
          minutes: 45,
          prose: 'The pudding sets nicely.',
        } satisfies Schemas['CraftOutcome'])
      }),
      http.get(api('/campaigns/:id/player/sheet'), () =>
        HttpResponse.json(
          made
            ? sheet({ inventory: [...sheet().inventory, { thing: thing({ id: 'bread-pudding', name: 'Bread Pudding', gear_slot: null }), count: 1, slots: [] }] })
            : sheet(),
        ),
      ),
    )
    renderApp(`${BASE}?craft=craft&station=workbench`)
    const dialog = await screen.findByRole('dialog', { name: 'Crafting' })
    expect(within(dialog).getByRole('radio', { name: 'Craft' })).toBeChecked()
    expect(await within(dialog).findByLabelText('Station')).toHaveValue('workbench')
    await userEvent.click(await within(dialog).findByRole('checkbox', { name: 'Bread Loaf (2)' }))
    await userEvent.type(within(dialog).getByLabelText('What do you want to make?'), 'Bread Pudding')
    await userEvent.type(within(dialog).getByLabelText('Notes'), 'Sweet, please.')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Make it' }))
    await waitFor(() => expect(sent).toHaveLength(1))
    expect(sent[0]?.body).toEqual({
      mode: 'craft',
      station_id: 'workbench',
      input_ids: ['bread'],
      target_id: null,
      intended_name: 'Bread Pudding',
      intended_kind: 'item',
      notes: 'Sweet, please.',
    })
    const result = await within(dialog).findByRole('region', { name: 'Result' })
    expect(result).toHaveTextContent('The pudding sets nicely.')
    expect(result).toHaveTextContent('45 minutes')
    expect(within(result).getByTestId('roll-die')).toHaveTextContent('14')
    expect(await within(result).findByText('Made: Bread Pudding')).toBeInTheDocument()
  })

  test('[FP-083] an implausible attempt says why; an AI outage keeps the choices', LONG, async () => {
    let call = 0
    server.use(
      http.post(api('/campaigns/:id/craft'), () => {
        call += 1
        if (call === 1) return problem(503, 'ai_unavailable', 'req-ai')
        return HttpResponse.json({ mode: 'harvest', plausible: false, reason: 'Nothing grows here.', consumed_ids: [], created_ids: [], minutes: 0, prose: '' })
      }),
    )
    renderApp(`${BASE}?craft=harvest&target=workbench`)
    const dialog = await screen.findByRole('dialog', { name: 'Crafting' })
    expect(within(dialog).getByRole('radio', { name: 'Harvest' })).toBeChecked()
    expect(await within(dialog).findByLabelText('Target')).toHaveValue('workbench')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Make it' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('The AI cannot be reached right now.')
    expect(within(dialog).getByLabelText('Target')).toHaveValue('workbench')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Make it' }))
    expect(await within(dialog).findByText('Nothing grows here.')).toBeInTheDocument()
  })
})

describe('Trade dialog', () => {
  const offer = (t: Schemas['Thing'], count: number, unit_price: number): Schemas['Offer'] => ({ thing: t, count, unit_price })
  const session = (overrides: Partial<Schemas['SessionView']> = {}): Schemas['SessionView'] => ({
    session_id: 'trade-1',
    npc_id: 'hedda-brook',
    expires: { day_index: 31, minute: 540 },
    buys: [offer(thing({ id: 'bread', name: 'Bread Loaf', gear_slot: null }), 2, 3)],
    sells: [offer(thing({ id: 'honey-jar', name: 'Honey Jar', gear_slot: null }), 4, 7)],
    player_currency: 7,
    merchant_currency: 2,
    check: null,
    response: '',
    refused: false,
    ...overrides,
  })

  test('[FP-084] prices come from the backend; quantities, haggling and the settlement', LONG, async () => {
    let shortfallRefused = false
    server.use(
      http.post(api('/campaigns/:id/npcs/hedda-brook/trade'), async ({ request }) => {
        await record(request)
        return HttpResponse.json(session())
      }),
      http.post(api('/campaigns/:id/trade/trade-1/haggle'), async ({ request }) => {
        await record(request)
        return HttpResponse.json(
          session({
            sells: [offer(thing({ id: 'honey-jar', name: 'Honey Jar', gear_slot: null }), 4, 6)],
            check: { player_roll: 15, merchant_roll: 9, player_total: 18, merchant_total: 12, margin: 6, outcome: 'success' },
            response: 'Fine, six it is.',
          }),
        )
      }),
      http.post(api('/campaigns/:id/trade/trade-1/commit'), async ({ request }) => {
        const body = (await record(request)) as { accept_shortfall: boolean }
        if (!body.accept_shortfall) {
          shortfallRefused = true
          return HttpResponse.json(
            { type: 'about:blank', title: 'Invalid action', status: 422, code: 'invalid_action', detail: 'merchant_insufficient_funds: 2 of 6', request_id: 'req-t' },
            { status: 422 },
          )
        }
        return HttpResponse.json({ settlement: { player_pays: 0, merchant_pays: 2, shortfall: 4 }, received_by_player: [], received_by_merchant: ['bread'] })
      }),
    )
    renderApp(`${BASE}?trade=hedda-brook`)
    const dialog = await screen.findByRole('dialog', { name: 'Trade with Hedda Brook' })
    const theirs = await within(dialog).findByRole('region', { name: 'Hedda Brook sells' })
    expect(theirs).toHaveTextContent('Honey Jar')
    expect(theirs).toHaveTextContent('7 each')
    expect(within(dialog).getByText('You have 7 coins, Hedda Brook has 2.')).toBeInTheDocument()

    await userEvent.type(within(dialog).getByLabelText('Your offer'), 'Six, and I carry it myself.')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Haggle' }))
    expect(await within(dialog).findByText('Fine, six it is.')).toBeInTheDocument()
    expect(within(dialog).getByText('Your roll 15 (18) against 9 (12)')).toBeInTheDocument()
    expect(within(dialog).getByRole('region', { name: 'Hedda Brook sells' })).toHaveTextContent('6 each')

    const mine = within(dialog).getByRole('region', { name: 'You sell' })
    const amount = within(mine).getByLabelText('How many Bread Loaf')
    await userEvent.clear(amount)
    await userEvent.type(amount, '2')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Trade' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Hedda Brook cannot pay all of it.')
    expect(shortfallRefused).toBe(true)
    await userEvent.click(within(dialog).getByRole('button', { name: 'Accept less and trade' }))
    expect(await within(dialog).findByText('Hedda Brook pays 2; 4 stay unpaid.')).toBeInTheDocument()
    const commits = sent.filter((s) => s.url.endsWith('/commit'))
    expect(commits.at(-1)?.body).toEqual({ player_items: [{ thing_id: 'bread', count: 2 }], merchant_items: [], accept_shortfall: true })
  })

  test('[FP-084] leaving without a deal concludes the session', async () => {
    server.use(
      http.post(api('/campaigns/:id/npcs/hedda-brook/trade'), () => HttpResponse.json(session())),
      http.post(api('/campaigns/:id/trade/trade-1/conclude'), async ({ request }) => {
        await record(request)
        return new HttpResponse(null, { status: 204 })
      }),
    )
    const { router } = renderApp(`${BASE}?trade=hedda-brook`)
    const dialog = await screen.findByRole('dialog', { name: 'Trade with Hedda Brook' })
    await within(dialog).findByRole('region', { name: 'You sell' })
    await userEvent.click(within(dialog).getByRole('button', { name: 'Leave' }))
    await waitFor(() => expect(router.state.location.search).toBe(''))
    expect(sent).toEqual([{ url: '/api/v1/campaigns/valley-days/trade/trade-1/conclude', body: null }])
  })

  test('[FP-084] a merchant who refuses ends the trade in the backend; leaving then sends nothing', LONG, async () => {
    server.use(
      http.post(api('/campaigns/:id/npcs/hedda-brook/trade'), () => HttpResponse.json(session())),
      http.post(api('/campaigns/:id/trade/trade-1/haggle'), () => HttpResponse.json(session({ refused: true, response: 'Get out of my shop.' }))),
      http.post(api('/campaigns/:id/trade/trade-1/conclude'), async ({ request }) => {
        await record(request)
        return new HttpResponse(null, { status: 204 })
      }),
    )
    const { router } = renderApp(`${BASE}?trade=hedda-brook`)
    const dialog = await screen.findByRole('dialog', { name: 'Trade with Hedda Brook' })
    await userEvent.type(await within(dialog).findByLabelText('Your offer'), 'Half price or nothing.')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Haggle' }))
    expect(await within(dialog).findByText('Get out of my shop.')).toBeInTheDocument()
    expect(within(dialog).getByText('Hedda Brook will not trade with you now.')).toBeInTheDocument()
    expect(within(dialog).queryByRole('button', { name: 'Trade' })).not.toBeInTheDocument()
    await userEvent.click(within(dialog).getByRole('button', { name: 'Leave' }))
    await waitFor(() => expect(router.state.location.search).toBe(''))
    expect(sent).toEqual([])
  })

  test('[FP-084] a merchant who will not trade at all says why', async () => {
    server.use(
      http.post(api('/campaigns/:id/npcs/hedda-brook/trade'), () =>
        HttpResponse.json(
          { type: 'about:blank', title: 'Invalid action', status: 422, code: 'invalid_action', detail: 'not_trading: refuses for now', request_id: 'req-n' },
          { status: 422 },
        ),
      ),
    )
    renderApp(`${BASE}?trade=hedda-brook`)
    const dialog = await screen.findByRole('dialog', { name: 'Trade with Hedda Brook' })
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('That action is not possible.')
  })
})
