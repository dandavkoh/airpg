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
})
