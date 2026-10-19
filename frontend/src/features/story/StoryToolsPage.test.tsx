import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { describe, expect, test } from 'vitest'
import { api, historyEntry, problem, renderApp, server } from '../../test/renderApp'

const PATH = '/campaigns/valley-days/story'
const page = <T,>(items: T[]) => ({ items, total: items.length, offset: 0, limit: 100 })
const gameMaster = (on: boolean) => server.use(http.get(api('/campaigns/:id/rules'), () => HttpResponse.json({ game_master_mode: on })))

describe('Story tools', () => {
  test('[FP-147] the story is filtered by a word; scene summaries are searched on the server', async () => {
    const asked: string[] = []
    gameMaster(false)
    server.use(
      http.get(api('/campaigns/:id/history'), () =>
        HttpResponse.json([historyEntry(), historyEntry({ id: 'h2', role: 'user', content: 'I look for the lamb.' })]),
      ),
      http.get(api('/campaigns/:id/story/scenes'), ({ request }) => {
        asked.push(new URL(request.url).searchParams.get('q') ?? '')
        return HttpResponse.json(page([{ start_entry_id: 'h1', end_entry_id: 'h2', summary: 'Ash meets Hedda.', details: ['A lamb is lost.'], quotes: [{ character: 'Hedda', text: 'Find her!' }] }]))
      }),
    )
    const user = userEvent.setup()
    renderApp(PATH)
    expect(await screen.findByText('2 entries')).toBeInTheDocument()
    await user.type(screen.getByRole('searchbox', { name: 'Search the story' }), 'lamb{Enter}')
    expect(screen.getByText('1 entry')).toBeInTheDocument()
    expect(within(screen.getByRole('list', { name: 'Story entries' })).getByText('I look for the lamb.')).toBeInTheDocument()

    await user.click(screen.getByRole('tab', { name: 'Scene summaries' }))
    expect(await screen.findByText('Ash meets Hedda.')).toBeInTheDocument()
    expect(screen.getByText('Hedda: “Find her!”')).toBeInTheDocument()
    await user.type(screen.getByRole('searchbox', { name: 'Search the scene summaries' }), 'Hedda{Enter}')
    await screen.findByText('Ash meets Hedda.')
    expect(asked).toEqual(['', 'Hedda'])
  })

  test('[FP-162] [FP-094] mysteries and plot notes show only in game master mode', async () => {
    gameMaster(false)
    renderApp(PATH)
    expect(await screen.findByRole('tab', { name: 'Story entries' })).toBeInTheDocument()
    expect(screen.queryByRole('tab', { name: 'Mysteries' })).not.toBeInTheDocument()
    expect(screen.queryByRole('tab', { name: 'Plot notes' })).not.toBeInTheDocument()
  })

  test('[FP-094] [FP-093] in game master mode the narrator\'s secrets can be read; a refusal (403) says why', async () => {
    gameMaster(true)
    server.use(
      http.get(api('/campaigns/:id/story/mysteries'), () =>
        HttpResponse.json({
          threads: [{ id: 't1', name: 'The lost lamb', status: 'active', keys: [], summary: 'Who took it?', constraints: [], box_ids: [] }],
          boxes: [{ id: 'b1', name: 'Wolf tracks', keys: [], text: 'Big paws by the river.', resolved: false, mentions: [] }],
        }),
      ),
      http.get(api('/campaigns/:id/story/plot'), () => problem(403, 'game_master_mode_required', 'req-plot')),
    )
    const user = userEvent.setup()
    renderApp(`${PATH}?tab=mysteries`)
    expect(await screen.findByText('Who took it?')).toBeInTheDocument()
    expect(screen.getByText('Big paws by the river.')).toBeInTheDocument()
    await user.click(screen.getByRole('tab', { name: 'Plot notes' }))
    expect(await screen.findByText('Only in game master mode.')).toBeInTheDocument()
  })

  test('[FP-161] scheduled events show their state and due time; none planned is said', async () => {
    gameMaster(false)
    server.use(
      http.get(api('/campaigns/:id/story/scheduled'), () =>
        HttpResponse.json(page([{ id: 'e1', event: 'The fair opens.', due: { day_index: 32, minute: 600 }, created: { day_index: 31, minute: 0 }, status: 'pending' }])),
      ),
    )
    const user = userEvent.setup()
    renderApp(`${PATH}?tab=scheduled`)
    const item = within(await screen.findByRole('list', { name: 'Planned events' })).getByRole('listitem')
    expect(item).toHaveTextContent('Planned')
    expect(item).toHaveTextContent('The fair opens.')
    expect(item).toHaveTextContent('Due 2. Mud, 10:00 AM')
    server.use(http.get(api('/campaigns/:id/story/scheduled'), () => HttpResponse.json(page([]))))
    await user.type(screen.getByRole('searchbox', { name: 'Search the planned events' }), 'x{Enter}')
    expect(await screen.findByText('Nothing is planned.')).toBeInTheDocument()
  })

  test('[FP-166] the story downloads as Markdown or JSON', async () => {
    gameMaster(false)
    renderApp(PATH)
    expect(await screen.findByRole('link', { name: 'Download as Markdown' })).toHaveAttribute('href', '/api/v1/campaigns/valley-days/export?format=markdown')
    expect(screen.getByRole('link', { name: 'Download as JSON' })).toHaveAttribute('download', 'valley-days.json')
  })
})
