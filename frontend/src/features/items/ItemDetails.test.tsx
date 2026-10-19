import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { describe, expect, test } from 'vitest'
import { api, problem, renderApp, server, thing } from '../../test/renderApp'

const blade = thing({
  id: 'fine-blade',
  name: 'Fine Blade',
  rarity: 'Rare',
  item_type: 'weapon',
  level: 6,
  value: 120,
  weight: 1.5,
  gear_slot: 'hands',
  properties: 'Never dulls.',
  description: 'Folded steel.',
  attribute_bonuses: { strength: 8 },
  effects_on_target: [{ id: 'bleeding', name: 'Bleeding', description: 'Loses blood.', attributes: [], skills: [], need_bars: [] }],
  is_salvageable: true,
})

describe('Item details', () => {
  test('[FP-157] [FP-080] a click on an item name shows all its values: rarity, type, level, value, weight, slot, bonuses, effects', async () => {
    server.use(http.get(api('/campaigns/:id/things/:tid'), () => HttpResponse.json({ thing: blade, contents: [] })))
    const { router } = renderApp('/campaigns/valley-days/character')
    await userEvent.click(await screen.findByRole('button', { name: 'Iron Helm' }))
    expect(router.state.location.search).toBe('?item=iron-helm')
    const dialog = await screen.findByRole('dialog', { name: 'Fine Blade' })
    const values = within(dialog).getByLabelText('Values')
    expect(values).toHaveTextContent('Typeweapon')
    expect(values).toHaveTextContent('Level6')
    expect(values).toHaveTextContent('Value120 coins')
    expect(values).toHaveTextContent('Weight1.5 kg')
    expect(values).toHaveTextContent('BonusesStrength +8')
    expect(dialog).toHaveTextContent('Rare')
    expect(dialog).toHaveTextContent('Properties: Never dulls.')
    expect(within(dialog).getByRole('region', { name: 'Effects on a target' })).toHaveTextContent('Bleeding: Loses blood.')
    expect(dialog).toHaveTextContent('Can be used as: salvageable')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Close' }))
    await waitFor(() => expect(router.state.location.search).toBe(''))
  })

  test('[FP-157] details open over another dialog and close alone', async () => {
    const chest = thing({ id: 'oak-chest', name: 'Oak Chest', kind: 'scenery', gear_slot: null, is_container: true })
    server.use(
      http.get(api('/campaigns/:id/things/:tid'), ({ params }) =>
        HttpResponse.json(params.tid === 'oak-chest' ? { thing: chest, contents: [{ thing: blade, count: 1 }] } : { thing: blade, contents: [] }),
      ),
    )
    const { router } = renderApp('/campaigns/valley-days?container=oak-chest')
    const container = await screen.findByRole('dialog', { name: 'Oak Chest' })
    await userEvent.click(await within(container).findByRole('button', { name: 'Fine Blade (1)' }))
    const details = await screen.findByRole('dialog', { name: 'Fine Blade' })
    expect(router.state.location.search).toBe('?container=oak-chest&item=fine-blade')
    await userEvent.click(within(details).getByRole('button', { name: 'Close' }))
    await waitFor(() => expect(router.state.location.search).toBe('?container=oak-chest'))
    expect(screen.getByRole('dialog', { name: 'Oak Chest' })).toBeInTheDocument()
  })

  test('[FP-157] a failed load shows its request id', async () => {
    server.use(http.get(api('/campaigns/:id/things/:tid'), () => problem(500, 'internal_error', 'req-item')))
    renderApp('/campaigns/valley-days/character?item=iron-helm')
    expect(await screen.findByText('Request ID: req-item')).toBeInTheDocument()
  })
})
