import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { describe, expect, test } from 'vitest'
import type { components } from '../../api/schema'
import { api, problem, renderApp, scene, server } from '../../test/renderApp'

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
  test('[FP-053] [FP-090] a quest with a time limit shows the time left; others have none', async () => {
    server.use(
      http.get(api('/campaigns/:id/quests'), () =>
        HttpResponse.json([quest({ id: 'rescue', name: 'Save Mira' }), quest({ id: 'other', name: 'Count Sheep' })]),
      ),
      http.get(api('/campaigns/:id/scene'), () =>
        HttpResponse.json(
          scene({
            trackers: [
              {
                tracker: { id: 'save-mira', name: 'Save Mira', kind: 'countdown', until: { day_index: 3, minute: 0 }, updated: { day_index: 0, minute: 0 } },
                remaining_minutes: 4320,
              },
            ],
          } as unknown as Parameters<typeof scene>[0]),
        ),
      ),
    )
    renderApp(PATH)
    expect(await screen.findByRole('article', { name: 'Save Mira' })).toHaveTextContent('3 days left')
    expect(screen.getByRole('article', { name: 'Count Sheep' })).not.toHaveTextContent('left')
  })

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

describe('quest management (S37)', () => {
  const calls: string[] = []
  const withQuest = () => {
    calls.length = 0
    server.use(
      http.get(api('/campaigns/:id/quests'), () => HttpResponse.json([quest()])),
      http.put(api('/campaigns/:id/quests/:qid/paused'), async ({ request }) => {
        calls.push(`paused ${String(((await request.json()) as { paused: boolean }).paused)}`)
        return HttpResponse.json(quest({ paused: true }))
      }),
      http.delete(api('/campaigns/:id/quests/:qid'), () => {
        calls.push('abandon')
        return new HttpResponse(null, { status: 204 })
      }),
      http.post(api('/campaigns/:id/quests/:qid/objectives/:oid/complete'), ({ params }) => {
        calls.push(`complete ${String(params.oid)}`)
        return HttpResponse.json(quest())
      }),
    )
  }

  test('[FP-143] a quest is paused, an objective is ticked by hand, and abandoning asks first', async () => {
    withQuest()
    renderApp(PATH)
    const card = await screen.findByRole('article', { name: 'Lost Lamb' })
    await userEvent.click(within(card).getByRole('button', { name: 'Pause Lost Lamb' }))
    await userEvent.click(within(card).getByRole('button', { name: 'Mark done: Bring it home' }))
    expect(within(card).queryByRole('button', { name: 'Mark done: Find the lamb' })).not.toBeInTheDocument()
    await userEvent.click(within(card).getByRole('button', { name: 'Abandon Lost Lamb' }))
    const dialog = screen.getByRole('dialog', { name: 'Abandon “Lost Lamb”?' })
    await userEvent.click(within(dialog).getByRole('button', { name: 'Abandon quest' }))
    await waitFor(() => expect(calls).toEqual(['paused true', 'complete home', 'abandon']))
  })

  test('[FP-143] a paused quest is resumed', async () => {
    withQuest()
    server.use(http.get(api('/campaigns/:id/quests'), () => HttpResponse.json([quest({ paused: true })])))
    renderApp(PATH)
    await userEvent.click(await screen.findByRole('button', { name: 'Resume Lost Lamb' }))
    await waitFor(() => expect(calls).toEqual(['paused false']))
  })

  test('[FP-143] the quest editor sends the whole quest; without game master mode it says why', async () => {
    let sent: Quest | undefined
    let allowed = false
    withQuest()
    server.use(
      http.put(api('/campaigns/:id/quests/:qid'), async ({ request }) => {
        if (!allowed) {
          allowed = true
          return HttpResponse.json(
            { type: 'about:blank', title: 'Forbidden', status: 403, code: 'game_master_mode_required', request_id: 'req-q' },
            { status: 403 },
          )
        }
        sent = (await request.json()) as Quest
        return HttpResponse.json(sent)
      }),
    )
    renderApp(PATH)
    await userEvent.click(await screen.findByRole('button', { name: 'Edit Lost Lamb' }))
    const dialog = screen.getByRole('dialog', { name: 'Edit “Lost Lamb”' })
    expect(within(dialog).getByLabelText('Secret notes')).toHaveValue('The wolf took it.')
    await userEvent.clear(within(dialog).getByLabelText('Name'))
    await userEvent.type(within(dialog).getByLabelText('Name'), 'The Lost Lamb')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Add objective' }))
    await userEvent.type(within(dialog).getByLabelText('Objective 4'), 'Thank Hedda')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Save quest' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Only in game master mode.')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Save quest' }))
    await waitFor(() => expect(sent?.name).toBe('The Lost Lamb'))
    expect(sent?.objectives.at(-1)).toMatchObject({ id: 'thank-hedda', description: 'Thank Hedda', optional: false, completed: false })
    expect(sent?.secret_notes).toBe('The wolf took it.')
  }, 20_000)
})
