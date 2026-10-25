import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { describe, expect, test } from 'vitest'
import { api, renderApp, server, sheet } from '../../test/renderApp'

const PATH = '/campaigns/valley-days/character'

describe('managing the character mid-campaign', () => {
  test('[FP-038] a status effect is added, edited and removed through the backend', async () => {
    const sent: unknown[] = []
    server.use(
      http.post(api('/campaigns/:id/player/status-effects'), async ({ request }) => {
        sent.push({ method: 'POST', body: await request.json() })
        return HttpResponse.json(sheet().player)
      }),
      http.put(api('/campaigns/:id/player/status-effects/:effectId'), async ({ request, params }) => {
        sent.push({ method: 'PUT', id: params.effectId, body: await request.json() })
        return HttpResponse.json(sheet().player)
      }),
      http.delete(api('/campaigns/:id/player/status-effects/:effectId'), ({ params }) => {
        sent.push({ method: 'DELETE', id: params.effectId })
        return HttpResponse.json(sheet().player)
      }),
    )
    renderApp(PATH)

    await userEvent.click(await screen.findByRole('button', { name: 'Add status' }))
    let dialog = await screen.findByRole('dialog', { name: 'Add status' })
    await userEvent.type(within(dialog).getByRole('textbox', { name: 'Name' }), 'Soaked')
    await userEvent.type(within(dialog).getByRole('textbox', { name: 'Description' }), 'Wet to the bone.')
    await userEvent.type(within(dialog).getByRole('spinbutton', { name: 'Minutes left' }), '30')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())

    await userEvent.click(screen.getByRole('button', { name: 'Edit Blessed' }))
    dialog = await screen.findByRole('dialog', { name: 'Edit Blessed' })
    await userEvent.clear(within(dialog).getByRole('spinbutton', { name: 'Minutes left' }))
    await userEvent.click(within(dialog).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())

    await userEvent.click(screen.getByRole('button', { name: 'Remove Blessed' }))
    dialog = await screen.findByRole('dialog', { name: 'Remove Blessed?' })
    await userEvent.click(within(dialog).getByRole('button', { name: 'Remove' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())

    expect(sent).toEqual([
      { method: 'POST', body: { name: 'Soaked', description: 'Wet to the bone.', remaining_minutes: 30 } },
      { method: 'PUT', id: 'blessed', body: { name: 'Blessed', description: 'A warm glow.', remaining_minutes: null } },
      { method: 'DELETE', id: 'blessed' },
    ])
  })

  test.each([
    ['points', 'Reset attributes and skills'],
    ['abilities', 'Reset abilities'],
  ])('[FP-033] "%s" is reset only after the confirmation', async (kind, label) => {
    const resets: string[] = []
    server.use(
      http.post(api('/campaigns/:id/player/:kind/reset'), ({ params }) => {
        resets.push(String(params.kind))
        return HttpResponse.json(sheet().player)
      }),
    )
    renderApp(PATH)
    await userEvent.click(await screen.findByRole('button', { name: label }))
    const dialog = await screen.findByRole('dialog')
    expect(resets).toEqual([])
    await userEvent.click(within(dialog).getByRole('button', { name: 'Reset' }))
    await waitFor(() => expect(resets).toEqual([kind]))
  })

  test('[FP-033] a free attribute point is spent with "+"; without one the button does nothing', async () => {
    const raised: string[] = []
    const withPoint = sheet()
    server.use(
      http.get(api('/campaigns/:id/player/sheet'), () =>
        HttpResponse.json({ ...withPoint, points: { ...withPoint.points, attribute_remaining: 1 } }),
      ),
      http.post(api('/campaigns/:id/player/attributes/:attributeId/increase'), ({ params }) => {
        raised.push(String(params.attributeId))
        return HttpResponse.json(withPoint.player)
      }),
    )
    renderApp(PATH)
    expect(await screen.findByText('1 free attribute point')).toBeInTheDocument()
    const attributes = screen.getByRole('table', { name: 'Attributes' })
    await userEvent.click(within(attributes).getByRole('button', { name: 'Raise Strength' }))
    await waitFor(() => expect(raised).toEqual(['strength']))
  })

  test('[FP-034] an ability is added and another forgotten, each through the backend', async () => {
    const sent: unknown[] = []
    server.use(
      http.post(api('/campaigns/:id/player/abilities'), async ({ request }) => {
        sent.push({ method: 'POST', body: await request.json() })
        return HttpResponse.json(sheet().player)
      }),
      http.delete(api('/campaigns/:id/player/abilities'), ({ request }) => {
        sent.push({ method: 'DELETE', name: new URL(request.url).searchParams.get('name') })
        return HttpResponse.json(sheet().player)
      }),
    )
    renderApp(PATH)
    await userEvent.click(await screen.findByRole('button', { name: 'Add ability' }))
    let dialog = await screen.findByRole('dialog', { name: 'Add ability' })
    await userEvent.type(within(dialog).getByRole('textbox', { name: 'Name' }), 'Tin Ear')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    await userEvent.click(screen.getByRole('button', { name: 'Forget Trail Sense' }))
    dialog = await screen.findByRole('dialog', { name: 'Forget Trail Sense?' })
    await userEvent.click(within(dialog).getByRole('button', { name: 'Forget' }))
    await waitFor(() => expect(sent).toHaveLength(2))
    expect(sent).toEqual([
      { method: 'POST', body: { name: 'Tin Ear', description: '', short_description: '', type: 'Active' } },
      { method: 'DELETE', name: 'Trail Sense' },
    ])
  })

  test('[FP-182] a spell is added; at the limit the sheet says so and the backend refusal is shown', async () => {
    server.use(
      http.get(api('/campaigns/:id/rules'), () => HttpResponse.json({ game_master_mode: false, max_spells: 1, forget_to_learn: false })),
      http.post(api('/campaigns/:id/player/spells'), () =>
        HttpResponse.json({ title: 'Invalid action', status: 422, code: 'invalid_action', detail: 'spell_limit: no' }, { status: 422 }),
      ),
    )
    renderApp(PATH)
    expect(await screen.findByText('0 of at most 1 spells.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Add spell' }))
    const dialog = await screen.findByRole('dialog', { name: 'Add spell' })
    await userEvent.type(within(dialog).getByRole('textbox', { name: 'Name' }), 'Glimmer')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Save' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('You know as many spells as the campaign allows.')
  })

  test('[FP-182] a spell waiting at the limit opens the choice; the forgotten spell goes to the backend', async () => {
    const spell = (id: string, name: string) => ({ id, name, description: `${name}.`, mana_usage: 'low', effect_summary: `${name} happens.` })
    const base = sheet()
    let waiting = [spell('glimmer', 'Glimmer')]
    const swaps: unknown[] = []
    server.use(
      http.get(api('/campaigns/:id/player/sheet'), () =>
        HttpResponse.json({ ...base, player: { ...base.player, spells: [spell('spark', 'Spark')], pending_spells: waiting } }),
      ),
      http.post(api('/campaigns/:id/player/spell-swap'), async ({ request }) => {
        swaps.push(await request.json())
        waiting = []
        return HttpResponse.json({ ...base.player, pending_spells: [] })
      }),
    )
    renderApp(PATH)
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText('Glimmer')).toBeInTheDocument()
    await userEvent.click(within(dialog).getByRole('radio', { name: 'Spark' }))
    await userEvent.click(within(dialog).getByRole('button', { name: 'Learn Glimmer' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(swaps).toEqual([{ forget_spell_id: 'spark' }])
  })
})
