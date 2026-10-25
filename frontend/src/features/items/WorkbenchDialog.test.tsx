import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { beforeEach, describe, expect, test } from 'vitest'
import { api, renderApp, scene, server, sheet, thing } from '../../test/renderApp'

const rifle = thing({
  id: 'rifle',
  name: 'Old Rifle',
  gear_slot: 'hands',
  module_slots: [
    { type: 'module', label: 'Module' },
    { type: 'module', label: 'Module' },
  ],
  installed_module_ids: ['scope'],
})
const scopeModule = thing({ id: 'scope', name: 'Scope', gear_slot: null, module_type: 'module' })
const silencer = thing({ id: 'silencer', name: 'Silencer', gear_slot: null, module_type: 'module' })
const crystal = thing({ id: 'crystal', name: 'Fire Crystal', gear_slot: null, module_type: 'crystal' })

let sent: { method: string; url: string; body: unknown }[] = []

beforeEach(() => {
  sent = []
  server.use(
    http.get(api('/campaigns/:id/player/sheet'), () =>
      HttpResponse.json(
        sheet({
          inventory: [
            { thing: rifle, count: 1, slots: [] },
            { thing: scopeModule, count: 1, slots: [] },
            { thing: silencer, count: 1, slots: [] },
            { thing: crystal, count: 1, slots: [] },
          ],
        } as unknown as Parameters<typeof sheet>[0]),
      ),
    ),
    http.post(api('/campaigns/:id/things/rifle/modules'), async ({ request }) => {
      sent.push({ method: 'POST', url: new URL(request.url).pathname, body: await request.json() })
      return HttpResponse.json(scene())
    }),
    http.delete(api('/campaigns/:id/things/rifle/modules/:mid'), ({ request }) => {
      sent.push({ method: 'DELETE', url: new URL(request.url).pathname, body: null })
      return HttpResponse.json(scene())
    }),
  )
})

describe('Module workbench', () => {
  test('[FP-180] the inventory hides installed modules and opens the workbench from the base item', async () => {
    const { router } = renderApp('/campaigns/valley-days/character')
    const base = await screen.findByRole('group', { name: 'Old Rifle (1)' })
    expect(base).toHaveTextContent('Modules: Scope')
    expect(screen.queryByRole('group', { name: 'Scope (1)' })).not.toBeInTheDocument()
    await userEvent.click(within(base).getByRole('button', { name: 'Modules (1/2)' }))
    expect(await screen.findByRole('dialog', { name: 'Modules of Old Rifle' })).toBeInTheDocument()
    expect(router.state.location.search).toBe('?workbench=rifle')
  })

  test('[FP-180] slots show what is installed; compatible modules are installed by click, others say why not', async () => {
    renderApp('/campaigns/valley-days?workbench=rifle')
    const dialog = await screen.findByRole('dialog', { name: 'Modules of Old Rifle' })
    const slots = within(dialog).getByRole('list', { name: 'Slots' })
    expect(within(slots).getAllByRole('listitem').map((li) => li.textContent)).toEqual([
      expect.stringContaining('Scope'),
      expect.stringContaining('free'),
    ])
    const available = within(dialog).getByRole('region', { name: 'Available modules' })
    expect(within(available).getByText('No free crystal slot')).toBeInTheDocument()
    expect(within(available).queryByRole('button', { name: 'Install Fire Crystal' })).not.toBeInTheDocument()
    await userEvent.click(within(available).getByRole('button', { name: 'Install Silencer' }))
    await waitFor(() => expect(sent).toEqual([{ method: 'POST', url: '/api/v1/campaigns/valley-days/things/rifle/modules', body: { module_id: 'silencer', slot_type: 'module' } }]))
    await userEvent.click(within(slots).getByRole('button', { name: 'Remove Scope' }))
    await waitFor(() => expect(sent[1]).toEqual({ method: 'DELETE', url: '/api/v1/campaigns/valley-days/things/rifle/modules/scope', body: null }))
  })

  test('[FP-180] the title carries the world\'s own name for modules', async () => {
    server.use(http.get(api('/campaigns/:id/scene'), () => HttpResponse.json(scene({ module_label: 'Materia' }))))
    renderApp('/campaigns/valley-days?workbench=rifle')
    expect(await screen.findByRole('dialog', { name: 'Materia: Old Rifle' })).toBeInTheDocument()
  })

  test('[FP-180] a module may also be dragged onto a free slot (optional)', async () => {
    renderApp('/campaigns/valley-days?workbench=rifle')
    const dialog = await screen.findByRole('dialog', { name: 'Modules of Old Rifle' })
    const module = await within(dialog).findByText('Silencer')
    const [, free] = within(within(dialog).getByRole('list', { name: 'Slots' })).getAllByRole('listitem')
    if (!free) throw new Error('the second slot is missing')
    const data = new Map<string, string>()
    const dataTransfer = { setData: (k: string, v: string) => data.set(k, v), getData: (k: string) => data.get(k) ?? '', dropEffect: '', effectAllowed: '' }
    fireEvent.dragStart(module, { dataTransfer })
    fireEvent.dragOver(free, { dataTransfer })
    fireEvent.drop(free, { dataTransfer })
    await waitFor(() => expect(sent[0]?.body).toEqual({ module_id: 'silencer', slot_type: 'module' }))
  })

  test('[FP-180] a refused install says why', async () => {
    server.use(
      http.post(api('/campaigns/:id/things/rifle/modules'), () =>
        HttpResponse.json(
          { type: 'about:blank', title: 'Invalid action', status: 422, code: 'invalid_action', detail: 'slots_full: no free slot', request_id: 'req-m' },
          { status: 422 },
        ),
      ),
    )
    renderApp('/campaigns/valley-days?workbench=rifle')
    const dialog = await screen.findByRole('dialog', { name: 'Modules of Old Rifle' })
    await userEvent.click(await within(dialog).findByRole('button', { name: 'Install Silencer' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('That slot is full.')
  })
})
