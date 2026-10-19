import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { describe, expect, test } from 'vitest'
import { api, problem, renderApp, scene, server } from '../../test/renderApp'

const PATH = '/campaigns/valley-days/game-master'
const gameMaster = (on: boolean) => server.use(http.get(api('/campaigns/:id/rules'), () => HttpResponse.json({ game_master_mode: on })))
const npc = { id: 'hedda-brook', name: 'Hedda Brook', aliases: [], short_description: 'A farmer.', location_id: 'village-green', is_dead: false, hidden_from_player: true }
const hedda = { id: 'hedda-brook', name: 'Hedda Brook', health: 10, attributes: {}, currency: 3, is_hostile: false, important_memories: ['The lamb ran off.'], relationships: { player: 'wary' }, personality: { goals: ['Find the lamb'] } }
const withGm = () => {
  gameMaster(true)
  server.use(
    http.get(api('/campaigns/:id/admin/npcs'), () => HttpResponse.json([npc])),
    http.get(api('/campaigns/:id/map/region'), () =>
      HttpResponse.json({ region_id: 'millbrook', nodes: [{ id: 'village-green', name: 'Village Green', region_id: 'millbrook', visited: true, favorite: false, stub: false, here: true }], edges: [] }),
    ),
    http.get(api('/campaigns/:id/factions'), () => HttpResponse.json([])),
    http.get(api('/campaigns/:id/actors/:aid'), () => HttpResponse.json(hedda)),
  )
}

describe('Game master', () => {
  test('[FP-162] without the mode there is no navigation entry, no banner, and the page says how to switch it on', async () => {
    gameMaster(false)
    renderApp(PATH)
    expect(await screen.findByText('Game master mode is off')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Switch in Rules & display' })).toHaveAttribute('href', '/campaigns/valley-days/rules')
    const nav = screen.getByRole('navigation', { name: 'Campaign' })
    expect(within(nav).queryByRole('link', { name: 'Game master' })).not.toBeInTheDocument()
    expect(screen.queryByText('Game master mode is on.')).not.toBeInTheDocument()
    expect(screen.queryByRole('form')).not.toBeInTheDocument()
  })

  test('[FP-162] in the mode a banner marks every view and a tool runs through the backend', async () => {
    withGm()
    const sent: unknown[] = []
    server.use(
      http.post(api('/campaigns/:id/admin/commands'), async ({ request }) => {
        sent.push(await request.json())
        return HttpResponse.json({ scene: scene(), actor: null })
      }),
    )
    const user = userEvent.setup()
    renderApp(PATH)
    expect(await screen.findByText('Game master mode is on.')).toBeInTheDocument()
    expect(within(screen.getByRole('navigation', { name: 'Campaign' })).getByRole('link', { name: 'Game master' })).toBeInTheDocument()
    await user.type(screen.getByRole('spinbutton', { name: 'Experience points' }), '50')
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Character' }), 'hedda-brook')
    await user.click(screen.getByRole('button', { name: 'Run' }))
    expect(await screen.findByText('Award experience: done.')).toBeInTheDocument()
    await user.selectOptions(screen.getByRole('combobox', { name: 'Tool' }), 'advance_time')
    await user.type(screen.getByRole('spinbutton', { name: 'Minutes' }), '120')
    await user.click(screen.getByRole('button', { name: 'Run' }))
    await screen.findByText('Let time pass: done.')
    expect(sent).toEqual([
      { type: 'award_xp', amount: 50, actor_id: 'hedda-brook' },
      { type: 'advance_time', minutes: 120 },
    ])
  })

  test('[FP-162] a refused tool shows why; a broken item JSON is caught before sending', async () => {
    withGm()
    server.use(http.post(api('/campaigns/:id/admin/commands'), () => problem(409, 'conflict', 'req-gm')))
    const user = userEvent.setup()
    renderApp(PATH)
    await user.click(await screen.findByRole('button', { name: 'Run' }))
    expect(await screen.findByText('Request ID: req-gm')).toBeInTheDocument()
    await user.selectOptions(screen.getByRole('combobox', { name: 'Tool' }), 'import_item')
    await user.type(screen.getByRole('textbox', { name: /Item \(JSON\)/ }), '{{broken')
    await user.click(screen.getByRole('button', { name: 'Run' }))
    expect(await screen.findByText('The item is not valid JSON.')).toBeInTheDocument()
  })

  test('[FP-050] [FP-161] every NPC with its place; editing sends only the changed fields', async () => {
    withGm()
    const patches: unknown[] = []
    server.use(
      http.put(api('/campaigns/:id/npcs/:aid'), async ({ request }) => {
        patches.push(await request.json())
        return HttpResponse.json(hedda)
      }),
    )
    const user = userEvent.setup()
    renderApp(PATH)
    const item = within(await screen.findByRole('list', { name: 'Every NPC' })).getByRole('listitem', { name: 'Hedda Brook' })
    expect(await within(item).findByText('At Village Green')).toBeInTheDocument()
    expect(item).toHaveTextContent('Hidden from the player')
    await user.click(within(item).getByRole('button', { name: 'Edit Hedda Brook' }))
    const dialog = await screen.findByRole('dialog', { name: 'Edit Hedda Brook' })
    const money = await within(dialog).findByRole('spinbutton', { name: 'Money' })
    await user.clear(money)
    await user.type(money, '12')
    await user.click(within(dialog).getByRole('checkbox', { name: 'Hostile' }))
    expect(within(dialog).getByRole('textbox', { name: 'Towards Ash' })).toHaveValue('wary')
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))
    expect(await screen.findByText('Hedda Brook saved.')).toBeInTheDocument()
    expect(patches).toEqual([{ currency: 12, is_hostile: true }])
  })

  test('[FP-050] field errors of the backend (422) stay in the editor', async () => {
    withGm()
    server.use(
      http.put(api('/campaigns/:id/npcs/:aid'), () =>
        HttpResponse.json(
          { type: 'about:blank', title: 'Invalid', status: 422, code: 'validation_error', request_id: 'r', errors: [{ loc: ['body', 'name'], msg: 'too short', type: 'string_too_short' }] },
          { status: 422 },
        ),
      ),
    )
    const user = userEvent.setup()
    renderApp(`${PATH}?npc=hedda-brook`)
    const dialog = await screen.findByRole('dialog', { name: 'Edit Hedda Brook' })
    await user.clear(await within(dialog).findByRole('textbox', { name: 'Name' }))
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))
    expect(await within(dialog).findByRole('textbox', { name: 'Name' })).toHaveAttribute('aria-invalid', 'true')
  })
})
