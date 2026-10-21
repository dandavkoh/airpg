import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { delay, http, HttpResponse } from 'msw'
import { describe, expect, test } from 'vitest'
import { formatDateTime } from '../../lib/format'
import { api, campaign, problem, renderApp, server, snapshot } from '../../test/renderApp'

const PAGE = '/campaigns/valley-days/snapshots'
const withCampaign = () => server.use(http.get(api('/campaigns/valley-days'), () => HttpResponse.json(campaign())))

describe('SnapshotsPage', () => {
  test('[FP-101] shows a skeleton while loading', async () => {
    server.use(http.get(api('/campaigns/valley-days'), async () => { await delay('infinite'); return HttpResponse.json(campaign()) }))
    renderApp(PAGE)
    expect(await screen.findByText('Loading…')).toBeInTheDocument()
  })

  test('[FP-101] an unknown campaign shows not_found with the request id', async () => {
    server.use(http.get(api('/campaigns/valley-days'), () => problem(404, 'not_found', 'req-404')))
    renderApp(PAGE)
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Not found.')
    expect(alert).toHaveTextContent('Request ID: req-404')
  })

  test('[FP-101] a failed snapshot list shows its error and request id', async () => {
    withCampaign()
    server.use(http.get(api('/campaigns/valley-days/snapshots'), () => problem(500, 'campaign_corrupt', 'req-snap')))
    renderApp(PAGE)
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('This campaign could not be read.')
    expect(alert).toHaveTextContent('Request ID: req-snap')
  })

  test('[FP-101] without snapshots the empty state offers to save one', async () => {
    withCampaign()
    let list: ReturnType<typeof snapshot>[] = []
    server.use(
      http.get(api('/campaigns/valley-days/snapshots'), () => HttpResponse.json(list)),
      http.post(api('/campaigns/valley-days/snapshots'), () => {
        list = [snapshot({ reason: 'manual', turn: 4 })]
        return HttpResponse.json(list[0], { status: 201 })
      }),
    )
    renderApp(PAGE)
    expect(await screen.findByText('No snapshots yet')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Save snapshot' }))
    expect(await screen.findByText('Saved by hand')).toBeInTheDocument()
  })

  test('[FP-101] lists snapshots newest first with reason, turn and date', async () => {
    withCampaign()
    server.use(
      http.get(api('/campaigns/valley-days/snapshots'), () =>
        HttpResponse.json([snapshot(), snapshot({ id: 'snap-2', seq: 2, turn: 3, reason: 'pre-restore' })]),
      ),
    )
    renderApp(PAGE)
    expect(await screen.findByRole('heading', { level: 1, name: 'Snapshots: Valley Days' })).toBeInTheDocument()
    const items = within(await screen.findByRole('list', { name: 'Snapshots, newest first' })).getAllByRole('listitem')
    expect(items[0]).toHaveTextContent('Before a restore')
    expect(items[1]).toHaveTextContent(`Autosave${'Turn 2 · '}${formatDateTime('2026-10-16T10:00:00Z', 'en')}`)
  })

  test('[FP-101] restore asks first, then restores and says so', async () => {
    withCampaign()
    let restored = ''
    server.use(
      http.get(api('/campaigns/valley-days/snapshots'), () => HttpResponse.json([snapshot()])),
      http.post(api('/campaigns/valley-days/snapshots/:sid/restore'), ({ params }) => {
        restored = String(params.sid)
        return HttpResponse.json(campaign())
      }),
    )
    renderApp(PAGE)
    await userEvent.click(await screen.findByRole('button', { name: /^Restore turn 2/ }))
    const dialog = screen.getByRole('dialog', { name: 'Restore this snapshot?' })
    expect(dialog).toHaveTextContent('The current state is saved as a snapshot first.')
    expect(restored).toBe('')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Restore' }))
    expect(await screen.findByText('Snapshot of turn 2 restored.')).toBeInTheDocument()
    expect(restored).toBe('snap-1')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  test('[FP-101] deleting a snapshot asks first, moves it to the trash and drops it from the list', async () => {
    withCampaign()
    let snapshots = [snapshot(), snapshot({ id: 'snap-2', seq: 2, turn: 3 })]
    let deleted = ''
    server.use(
      http.get(api('/campaigns/valley-days/snapshots'), () => HttpResponse.json(snapshots)),
      http.delete(api('/campaigns/valley-days/snapshots/:sid'), ({ params }) => {
        deleted = String(params.sid)
        snapshots = snapshots.filter((s) => s.id !== deleted)
        return new HttpResponse(null, { status: 204 })
      }),
    )
    renderApp(PAGE)
    await userEvent.click(await screen.findByRole('button', { name: /^Delete turn 2/ }))
    const dialog = screen.getByRole('dialog', { name: 'Delete this snapshot?' })
    expect(dialog).toHaveTextContent('trash')
    expect(deleted).toBe('')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Move to trash' }))
    expect(await screen.findByText('Snapshot of turn 2 moved to the trash.')).toBeInTheDocument()
    expect(deleted).toBe('snap-1')
    const list = screen.getByRole('list', { name: 'Snapshots, newest first' })
    expect(await within(list).findAllByRole('listitem')).toHaveLength(1)
  })

  test('[FP-101] a failed restore stays in the dialog with the request id', async () => {
    withCampaign()
    server.use(
      http.get(api('/campaigns/valley-days/snapshots'), () => HttpResponse.json([snapshot()])),
      http.post(api('/campaigns/valley-days/snapshots/:sid/restore'), () => problem(409, 'conflict', 'req-turn')),
    )
    renderApp(PAGE)
    await userEvent.click(await screen.findByRole('button', { name: /^Restore turn 2/ }))
    await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Restore' }))
    const alert = await within(screen.getByRole('dialog')).findByRole('alert')
    expect(alert).toHaveTextContent('Request ID: req-turn')
  })
})
