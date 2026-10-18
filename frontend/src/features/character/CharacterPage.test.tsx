import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { describe, expect, test } from 'vitest'
import { api, problem, renderApp, server, sheet } from '../../test/renderApp'

const PATH = '/campaigns/valley-days/character'

const refused = (code: string) =>
  HttpResponse.json(
    { title: 'Invalid action', status: 422, code: 'invalid_action', detail: `${code}: no`, request_id: 'req-7' },
    { status: 422 },
  )

describe('character sheet', () => {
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
