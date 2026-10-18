import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { describe, expect, test } from 'vitest'
import type { components } from '../../api/schema'
import { api, problem, renderApp, server } from '../../test/renderApp'

type Quest = components['schemas']['Quest']
const PATH = '/campaigns/valley-days/quests'

const quest = (overrides: Partial<Quest> = {}): Quest =>
  ({
    id: 'lost-lamb',
    name: 'Lost Lamb',
    description: 'A lamb strayed towards the river.',
    objectives: [
      { id: 'find', description: 'Find the lamb', optional: false, completed: true },
      { id: 'home', description: 'Bring it home', optional: false, completed: false },
      { id: 'fence', description: 'Mend the fence', optional: true, completed: false },
    ],
    rewards: { xp: 10, currency: 3, items: ['Wool Scarf'], faction_reputation: {}, dispositions: [] },
    secret_notes: 'The wolf took it.',
    completed: false,
    paused: false,
    reward_claimed: false,
    ...overrides,
  }) as Quest

describe('quests', () => {
  test('[FP-143] without quests the page says what comes next', async () => {
    renderApp(PATH)
    expect(await screen.findByText('No quests yet')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Back to the adventure' })).toHaveAttribute('href', '/campaigns/valley-days')
  })

  test('[FP-090] the quest log shows objectives, optional ones and rewards; never the secret notes', async () => {
    server.use(
      http.get(api('/campaigns/:id/quests'), () =>
        HttpResponse.json([quest(), quest({ id: 'old-debt', name: 'Old Debt', completed: true, objectives: [] })]),
      ),
    )
    renderApp(PATH)
    const open = await screen.findByRole('region', { name: 'Open quests' })
    const objectives = within(open).getByRole('list', { name: 'Objectives' })
    expect(within(objectives).getAllByRole('listitem')).toHaveLength(3)
    expect(within(objectives).getAllByRole('listitem')[0]).toHaveTextContent(/Find the lamb.*done/)
    expect(within(objectives).getAllByRole('listitem')[2]).toHaveTextContent(/Mend the fence.*optional/)
    expect(open).toHaveTextContent('Rewards: 10 XP · 3 coins · Wool Scarf')
    expect(open).not.toHaveTextContent('The wolf took it.')
    expect(screen.getByRole('region', { name: 'Completed' })).toHaveTextContent('Old Debt')
  })

  test('[FP-090] an offer is accepted or declined on the quests page', async () => {
    const answers: unknown[] = []
    let offers = [quest({ id: 'q1', name: 'Lost Lamb' }), quest({ id: 'q2', name: 'Wolf Trouble' })]
    let log: Quest[] = []
    server.use(
      http.get(api('/campaigns/:id/quest-offers'), () => HttpResponse.json(offers)),
      http.get(api('/campaigns/:id/quests'), () => HttpResponse.json(log)),
      http.post(api('/campaigns/:id/quest-offers/:qid'), async ({ request, params }) => {
        const { accept } = (await request.json()) as { accept: boolean }
        answers.push({ quest: params.qid, accept })
        const answered = offers.find((offer) => offer.id === params.qid)
        offers = offers.filter((offer) => offer.id !== params.qid)
        if (accept && answered) log = [...log, answered]
        return HttpResponse.json(log) // the backend answers with the log
      }),
    )
    renderApp(PATH)
    const offered = await screen.findByRole('region', { name: 'Offered to you' })
    const offer = (name: string) => within(offered).getByRole('heading', { name }).closest('li') ?? offered
    await userEvent.click(within(offer('Lost Lamb')).getByRole('button', { name: 'Accept' }))
    await userEvent.click(within(offer('Wolf Trouble')).getByRole('button', { name: 'Decline' }))
    await waitFor(() => expect(screen.queryByRole('region', { name: 'Offered to you' })).not.toBeInTheDocument())
    expect(answers).toEqual([
      { quest: 'q1', accept: true },
      { quest: 'q2', accept: false },
    ])
    expect(within(screen.getByRole('region', { name: 'Open quests' })).getByText('Lost Lamb')).toBeInTheDocument()
    expect(screen.queryByText('Wolf Trouble')).not.toBeInTheDocument()
  })

  test('[FP-143] a failed quest log shows its error and a retry', async () => {
    server.use(http.get(api('/campaigns/:id/quests'), () => problem(500, 'internal_error', 'req-q')))
    renderApp(PATH)
    expect(await screen.findByText('Request ID: req-q')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })
})
