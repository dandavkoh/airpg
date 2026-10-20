import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { delay, http, HttpResponse } from 'msw'
import { describe, expect, test } from 'vitest'
import { formatDateTime } from '../../lib/format'
import { api, campaign, problem, renderApp, server } from '../../test/renderApp'

describe('CampaignsPage', () => {
  test('[NF-06] shows a skeleton while the list loads', async () => {
    server.use(http.get(api('/campaigns'), async () => { await delay('infinite'); return HttpResponse.json([]) }))
    renderApp('/')
    expect(await screen.findByText('Loading…')).toBeInTheDocument()
  })

  test('[NF-06] a failed list shows the message for its code, the request id and a retry', async () => {
    server.use(http.get(api('/campaigns'), () => problem(500, 'internal_error', 'req-list')))
    renderApp('/')
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Unexpected server error.')
    expect(alert).toHaveTextContent('Request ID: req-list')

    server.use(http.get(api('/campaigns'), () => HttpResponse.json([campaign()])))
    await userEvent.click(within(alert).getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('heading', { name: 'Valley Days' })).toBeInTheDocument()
  })

  test('[NF-06] without campaigns the empty state says so', async () => {
    renderApp('/')
    expect(await screen.findByText('No adventure yet')).toBeInTheDocument()
  })

  test('[NF-06] lists campaigns in backend order with last played (Intl) and turns', async () => {
    const older = campaign({ id: 'old-roads', name: 'Old Roads', last_turn: 1, updated_at: '2026-09-01T12:00:00Z' })
    server.use(http.get(api('/campaigns'), () => HttpResponse.json([campaign(), older])))
    renderApp('/')
    const items = await screen.findAllByRole('article')
    expect(items.map((item) => item.querySelector('h2')?.textContent)).toEqual(['Valley Days', 'Old Roads'])
    const valley = screen.getByRole('article', { name: 'Valley Days' })
    expect(valley).toHaveTextContent(`Last played ${formatDateTime('2026-10-17T19:30:00Z', 'en')} · 4 turns`)
    expect(screen.getByRole('article', { name: 'Old Roads' })).toHaveTextContent('1 turn')
    expect(within(valley).getByRole('link', { name: 'Snapshots: Valley Days' })).toHaveAttribute(
      'href',
      '/campaigns/valley-days/snapshots',
    )
  })

  test('[FP-100] delete asks first; cancel keeps the campaign', async () => {
    let deleted = false
    server.use(
      http.get(api('/campaigns'), () => HttpResponse.json([campaign()])),
      http.delete(api('/campaigns/valley-days'), () => { deleted = true; return new HttpResponse(null, { status: 204 }) }),
    )
    renderApp('/')
    const trigger = await screen.findByRole('button', { name: 'Delete Valley Days' })
    await userEvent.click(trigger)
    const dialog = screen.getByRole('dialog', { name: 'Delete “Valley Days”?' })
    expect(dialog).toHaveTextContent('moves to the trash')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(trigger).toHaveFocus()
    expect(deleted).toBe(false)
  })

  test('[FP-100] confirming moves the campaign to the trash, refreshes the list and says so', async () => {
    let list = [campaign()]
    server.use(
      http.get(api('/campaigns'), () => HttpResponse.json(list)),
      http.delete(api('/campaigns/valley-days'), () => { list = []; return new HttpResponse(null, { status: 204 }) }),
    )
    renderApp('/')
    await userEvent.click(await screen.findByRole('button', { name: 'Delete Valley Days' }))
    await userEvent.click(screen.getByRole('button', { name: 'Move to trash' }))
    expect(await screen.findByText('“Valley Days” is in the trash now.')).toBeInTheDocument()
    expect(await screen.findByText('No adventure yet')).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  test('[FP-100] a failed delete stays in the dialog with the request id', async () => {
    server.use(
      http.get(api('/campaigns'), () => HttpResponse.json([campaign()])),
      http.delete(api('/campaigns/valley-days'), () => problem(409, 'conflict', 'req-busy')),
    )
    renderApp('/')
    await userEvent.click(await screen.findByRole('button', { name: 'Delete Valley Days' }))
    await userEvent.click(screen.getByRole('button', { name: 'Move to trash' }))
    const alert = await within(screen.getByRole('dialog')).findByRole('alert')
    expect(alert).toHaveTextContent('That conflicts with the current state.')
    expect(alert).toHaveTextContent('Request ID: req-busy')
    // behind the open modal, hidden from assistive tech but still listed
    expect(screen.getByRole('heading', { name: 'Valley Days', hidden: true })).toBeInTheDocument()
  })

  test('[FP-100] the whole delete flow works with the keyboard alone', async () => {
    let list = [campaign()]
    server.use(
      http.get(api('/campaigns'), () => HttpResponse.json(list)),
      http.delete(api('/campaigns/valley-days'), () => { list = []; return new HttpResponse(null, { status: 204 }) }),
    )
    renderApp('/')
    const trigger = await screen.findByRole('button', { name: 'Delete Valley Days' })
    trigger.focus()
    await userEvent.keyboard('{Enter}')
    const confirm = within(screen.getByRole('dialog')).getByRole('button', { name: 'Move to trash' })
    while (document.activeElement !== confirm) await userEvent.tab()
    await userEvent.keyboard('{Enter}')
    await waitFor(() => expect(screen.getByText('No adventure yet')).toBeInTheDocument())
  })

  test('[NF-06] a campaign is renamed in a dialog; an invalid name shows its field error', async () => {
    let list = [campaign()]
    let sent: unknown = null
    server.use(
      http.get(api('/campaigns'), () => HttpResponse.json(list)),
      http.patch(api('/campaigns/valley-days'), async ({ request }) => {
        sent = await request.json()
        const { name } = sent as { name: string }
        if (!name.trim())
          return HttpResponse.json(
            { type: 'about:blank', title: 'Invalid', status: 422, code: 'validation_error', request_id: 'r', errors: [{ loc: ['body', 'name'], msg: 'too short', type: 'string_too_short' }] },
            { status: 422 },
          )
        list = [campaign({ name })]
        return HttpResponse.json(list[0])
      }),
    )
    renderApp('/')
    await userEvent.click(await screen.findByRole('button', { name: 'Rename Valley Days' }))
    const dialog = screen.getByRole('dialog', { name: 'Rename “Valley Days”' })
    const input = within(dialog).getByRole('textbox', { name: 'Name' })
    expect(input).toHaveValue('Valley Days')
    await userEvent.clear(input)
    await userEvent.type(input, ' ')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Save name' }))
    expect(await within(dialog).findByText('Please fill this in.')).toBeInTheDocument()
    await userEvent.clear(input)
    await userEvent.type(input, 'River Nights{Enter}')
    expect(await screen.findByRole('heading', { name: 'River Nights' })).toBeInTheDocument()
    expect(sent).toEqual({ name: 'River Nights' })
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })
})
