import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { describe, expect, test } from 'vitest'
import type { components } from '../../api/schema'
import { api, renderApp, scene, server, sheet, thing } from '../../test/renderApp'

type Schemas = components['schemas']
const PATH = '/campaigns/valley-days/character'

const spell = (id: string, name: string, mana_usage: Schemas['ManaUsage']): Schemas['Spell'] => ({
  id,
  name,
  description: `${name}.`,
  mana_usage,
  effect_summary: `${name} happens.`,
})

const withSpells = () =>
  sheet({
    spells: [
      { spell: spell('spark', 'Spark', 'low'), cost: 10, affordable: true },
      { spell: spell('storm', 'Storm', 'high'), cost: 50, affordable: false },
    ],
  } as unknown as Parameters<typeof sheet>[0])

const blade = thing({ id: 'arm-blade', name: 'Arm Blade', gear_slot: null, implant_slot: 'arm' })
const eye = thing({ id: 'glass-eye', name: 'Glass Eye', gear_slot: null, implant_slot: 'eye' })

const withImplants = () =>
  sheet({
    player: { ...sheet().player, implants: { arm: ['arm-blade'] } },
    implant_capacity: 1,
    inventory: [...sheet().inventory, { thing: blade, count: 1, slots: [] }, { thing: eye, count: 1, slots: [] }],
  } as unknown as Parameters<typeof sheet>[0])

describe('spells', () => {
  test('[FP-182] each spell shows the mana cost from the backend and its effect, and grows with the character; casting drafts the action', async () => {
    server.use(http.get(api('/campaigns/:id/player/sheet'), () => HttpResponse.json(withSpells())))
    const { router } = renderApp(PATH)
    const spells = await screen.findByRole('region', { name: 'Spells' })
    const spark = within(spells).getByRole('listitem', { name: 'Spark' })
    expect(spark).toHaveTextContent('Costs 10 mana')
    expect(spells).toHaveTextContent('Spells have no level of their own: they grow with you.')
    expect(spark).toHaveTextContent('Spark happens.')
    await userEvent.click(within(spark).getByRole('button', { name: 'Cast Spark' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/campaigns/valley-days'))
    expect(await screen.findByRole('textbox', { name: 'Your action' })).toHaveValue('I cast Spark.')
    await waitFor(() => expect(router.state.location.search).toBe(''))
  })

  test('[FP-182] a spell is edited in a dialog: name, mana usage, effect and description go to the backend', async () => {
    const sent: unknown[] = []
    server.use(
      http.get(api('/campaigns/:id/player/sheet'), () => HttpResponse.json(withSpells())),
      http.put(api('/campaigns/:id/player/spells/:spellId'), async ({ request, params }) => {
        sent.push({ id: params.spellId, body: await request.json() })
        return HttpResponse.json(sheet().player)
      }),
    )
    renderApp(PATH)
    await userEvent.click(await screen.findByRole('button', { name: 'Edit Spark' }))
    const dialog = await screen.findByRole('dialog', { name: 'Edit Spark' })
    expect(dialog).toHaveTextContent('Spells have no level of their own: they grow with you.')
    const name = within(dialog).getByRole('textbox', { name: 'Name' })
    await userEvent.clear(name)
    await userEvent.type(name, 'Ember')
    await userEvent.selectOptions(within(dialog).getByRole('combobox', { name: 'Mana usage' }), 'medium')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(sent).toEqual([
      { id: 'spark', body: { name: 'Ember', description: 'Spark.', effect_summary: 'Spark happens.', mana_usage: 'medium' } },
    ])
  })

  test('[FP-182] a name another spell has is refused in the dialog, which stays open', async () => {
    server.use(
      http.get(api('/campaigns/:id/player/sheet'), () => HttpResponse.json(withSpells())),
      http.put(api('/campaigns/:id/player/spells/:spellId'), () =>
        HttpResponse.json({ title: 'Invalid action', status: 422, code: 'invalid_action', detail: 'already_known: no' }, { status: 422 }),
      ),
    )
    renderApp(PATH)
    await userEvent.click(await screen.findByRole('button', { name: 'Edit Spark' }))
    const dialog = await screen.findByRole('dialog', { name: 'Edit Spark' })
    await userEvent.click(within(dialog).getByRole('button', { name: 'Save' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('You already know a spell with this name.')
  })

  test('[FP-182] without enough mana the spell cannot be cast; the backend decides that', async () => {
    server.use(http.get(api('/campaigns/:id/player/sheet'), () => HttpResponse.json(withSpells())))
    const { router } = renderApp(PATH)
    const storm = await screen.findByRole('listitem', { name: 'Storm' })
    const cast = within(storm).getByRole('button', { name: 'Cast Storm' })
    expect(cast).toHaveAttribute('aria-disabled', 'true')
    expect(storm).toHaveTextContent('Not enough mana')
    await userEvent.click(cast)
    expect(router.state.location.pathname).toBe(PATH)
  })

  test('[FP-182] no spells', async () => {
    renderApp(PATH)
    expect(await screen.findByText('No spells learned.')).toBeInTheDocument()
  })
})

describe('implants', () => {
  test('[FP-181] implanted items show per slot with the capacity; carried implants go in, implanted ones come out', async () => {
    const sent: string[] = []
    server.use(
      http.get(api('/campaigns/:id/player/sheet'), () => HttpResponse.json(withImplants())),
      http.post(api('/campaigns/:id/player/implants'), async ({ request }) => {
        sent.push(`in ${((await request.json()) as { item_id: string }).item_id}`)
        return HttpResponse.json(sheet().player)
      }),
      http.delete(api('/campaigns/:id/player/implants/:itemId'), ({ params }) => {
        sent.push(`out ${String(params.itemId)}`)
        return HttpResponse.json(sheet().player)
      }),
    )
    renderApp(PATH)
    const implants = await screen.findByRole('region', { name: 'Implants' })
    expect(within(implants).getByText('arm: 1 of 1')).toBeInTheDocument()
    expect(implants).toHaveTextContent('Arm Blade')
    expect(within(implants).queryByRole('button', { name: 'Implant Arm Blade' })).not.toBeInTheDocument()
    await userEvent.click(within(implants).getByRole('button', { name: 'Remove implant Arm Blade' }))
    await userEvent.click(within(implants).getByRole('button', { name: 'Implant Glass Eye' }))
    await waitFor(() => expect(sent).toEqual(['out arm-blade', 'in glass-eye']))
  })

  test('[FP-181] the panel carries the world\'s own name for implants', async () => {
    server.use(
      http.get(api('/campaigns/:id/player/sheet'), () => HttpResponse.json(withImplants())),
      http.get(api('/campaigns/:id/scene'), () => HttpResponse.json(scene({ implant_label: 'Cyberware' }))),
    )
    renderApp(PATH)
    const implants = await screen.findByRole('region', { name: 'Cyberware' })
    expect(within(implants).getByText('arm: 1 of 1')).toBeInTheDocument()
  })

  test('[FP-181] a full slot is refused with the reason', async () => {
    server.use(
      http.get(api('/campaigns/:id/player/sheet'), () => HttpResponse.json(withImplants())),
      http.post(api('/campaigns/:id/player/implants'), () =>
        HttpResponse.json(
          { type: 'about:blank', title: 'Invalid action', status: 422, code: 'invalid_action', detail: 'slots_full: slot eye is full', request_id: 'req-i' },
          { status: 422 },
        ),
      ),
    )
    renderApp(PATH)
    const implants = await screen.findByRole('region', { name: 'Implants' })
    await userEvent.click(within(implants).getByRole('button', { name: 'Implant Glass Eye' }))
    expect(await within(implants).findByRole('alert')).toHaveTextContent('That slot is full.')
  })
})
