import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { delay, http, HttpResponse } from 'msw'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import type { components } from '../../api/schema'
import type { TurnRecord } from '../../api/sse'
import { themes } from '../../design/theme/registry'
import { installFakeEventSource, latestStream } from '../../test/FakeEventSource'
import { api, historyEntry, problem, renderApp, scene, server } from '../../test/renderApp'

type Schemas = components['schemas']
const PATH = '/campaigns/valley-days'
const NARRATION = 'Hedda points at the mill.\n\nThe wheel creaks.'

// numbers that no client-side sum could produce: the card must show them exactly as sent
const ROLL: Schemas['Roll'] = {
  reason: 'It is not obvious.',
  skill: 'perception',
  attribute: 'wisdom',
  result: {
    difficulty: 'easy',
    dc: 31,
    die: 7,
    skill: 2,
    attribute_bonus: 1,
    circumstance: 0,
    total: 23,
    margin: -8,
    degree: 'barely_failed',
  },
}

const turn = (overrides: Partial<TurnRecord> = {}): TurnRecord =>
  ({
    id: 't1',
    number: 1,
    text: 'I look around.',
    status: 'completed',
    created_at: '2026-10-18T10:00:00Z',
    roll: ROLL,
    outcome: 'barely_failed',
    narration: NARRATION,
    entry_id: 'h3',
    applied: [
      { change: { type: 'item_appear', name: 'Copper Coin', quantity: 1, actor_id: 'player' }, commands: [] },
      { change: { type: 'currency', amount: 2 }, commands: [] },
      { change: { type: 'time_passed', minutes: 10 }, commands: [] },
      { change: { type: 'mystery', name: 'The sealed door', text: 'secret', resolved: false }, commands: [] },
    ],
    rejected: [],
    notes: [],
    events: [],
    attacks: [],
    upkeep: [],
    ai_calls: [],
    ...overrides,
  }) as unknown as TurnRecord

const played = [
  historyEntry(),
  historyEntry({ id: 'h2', role: 'user', kind: 'player-input', content: 'I look around.' }),
  historyEntry({ id: 'h3', role: 'assistant', kind: 'player-action', content: NARRATION }),
]

let posted: Schemas['TurnRequest'][] = []
let afterTurn = false
let record = turn()

beforeEach(() => {
  posted = []
  afterTurn = false
  record = turn()
  sessionStorage.clear()
  localStorage.clear()
  installFakeEventSource()
  server.use(
    http.get(api('/campaigns/:id/history'), () => HttpResponse.json(afterTurn ? played : [historyEntry()])),
    http.post(api('/campaigns/:id/turns'), async ({ request }) => {
      const body = (await request.json()) as Schemas['TurnRequest']
      posted.push(body)
      return HttpResponse.json(turn({ id: body.client_turn_id, status: 'running' }), { status: 202 })
    }),
    http.get(api('/campaigns/:id/turns/:tid'), () => {
      afterTurn = record.status === 'completed'
      return HttpResponse.json(record)
    }),
  )
})

const input = () => screen.findByRole('textbox', { name: 'Your action' })

async function startTurn(text = 'I look around.') {
  await userEvent.type(await input(), `${text}{Enter}`)
  await waitFor(() => expect(posted).toHaveLength(1))
  return latestStream()
}

describe('AdventurePage', () => {
  test('[FP-140] shows the story in the campaign language, the scene and the game time', async () => {
    server.use(http.get(api('/campaigns/:id/scene'), () => HttpResponse.json(scene({ language: 'pt-BR' }))))
    renderApp(PATH)
    const intro = await screen.findByText('Morning mist lies on the Village Green.')
    expect(intro).toHaveAttribute('lang', 'pt-BR')
    expect(screen.getByRole('heading', { level: 1, name: 'Valley Days' })).toBeInTheDocument()
    const sceneArea = screen.getByRole('complementary', { name: 'Scene' })
    expect(within(sceneArea).getByRole('heading', { name: 'Village Green' })).toHaveAttribute('lang', 'pt-BR')
    expect(within(sceneArea).getByText('Hedda Brook')).toBeInTheDocument()
    expect(within(sceneArea).getByText('Rain Barrel')).toBeInTheDocument()
    expect(within(sceneArea).getByRole('button', { name: /To Old Mill/ })).toHaveTextContent('unexplored')
    // world calendar names by index, time of day via Intl: no date text from the AI
    expect(await within(sceneArea).findByText('Moonday, Mud 1, 8:00 AM')).toBeInTheDocument()
  })

  test('[FP-037] a dead player gets the game over with a way to a save; a corpse is marked and cannot trade', async () => {
    const base = scene()
    server.use(
      http.get(api('/campaigns/:id/scene'), () =>
        HttpResponse.json(
          scene({
            player: { ...base.player, health: 0, is_dead: true },
            present: base.present.map((actor) => ({ ...actor, health: 0, is_dead: true })),
          }),
        ),
      ),
    )
    renderApp(PATH)
    expect(await screen.findByText('You are dead')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Load a save' })).toHaveAttribute('href', '/campaigns/valley-days/snapshots')
    expect(screen.queryByRole('textbox', { name: 'Your action' })).not.toBeInTheDocument()
    const sceneArea = screen.getByRole('complementary', { name: 'Scene' })
    expect(within(sceneArea).getByText('dead')).toBeInTheDocument()
    expect(within(sceneArea).queryByRole('button', { name: /Trade/ })).not.toBeInTheDocument()
  })

  test('[FP-039] [FP-061] [FP-080] the scene shows the needs, the regions around this one and the rarity of things', async () => {
    const base = scene()
    server.use(
      http.get(api('/campaigns/:id/scene'), () =>
        HttpResponse.json(
          scene({
            needs: [{ id: 'mana', name: 'Mana', value: 20, min: 0, max: 100, state: { value: 25, name: 'Drained', sentence: '', effect: '' } }],
            region_path: [{ id: 'vale', name: 'The Vale' }],
            things: [{ thing: { ...base.things[0]?.thing, id: 'gem', name: 'Star Gem', kind: 'item', rarity: 'Legendary' } as components['schemas']['Thing'], count: 1 }],
          }),
        ),
      ),
    )
    renderApp(PATH)
    const needs = await screen.findByRole('region', { name: 'Your needs' })
    expect(within(needs).getByRole('meter', { name: 'Mana' })).toHaveAttribute('aria-valuetext', 'Drained (20 / 100)')
    expect(screen.getByText(/The Vale › /)).toBeInTheDocument()
    expect(screen.getByText('Legendary')).toHaveClass('text-rarity-legendary')
  })

  test('[FP-053] trackers show time left, time up and progress; one is added in days and one removed', async () => {
    const tracker = (id: string, name: string, kind: components['schemas']['Tracker']['kind'], extra: object) =>
      ({ id, name, kind, updated: { day_index: 0, minute: 0 }, description: '', note: '', hidden_from_player: false, ...extra }) as components['schemas']['Tracker']
    const sent: unknown[] = []
    server.use(
      http.get(api('/campaigns/:id/scene'), () =>
        HttpResponse.json(
          scene({
            trackers: [
              { tracker: tracker('save-mira', 'Save Mira', 'countdown', { until: { day_index: 2, minute: 365 } }), remaining_minutes: 3245 },
              { tracker: tracker('noon', 'Noon', 'countdown', { until: { day_index: 0, minute: 720 } }), remaining_minutes: -5 },
              { tracker: tracker('bowls', 'Bowls', 'progress', { value: 2, total: 5 }), remaining_minutes: null },
            ],
          }),
        ),
      ),
      http.post(api('/campaigns/:id/trackers'), async ({ request }) => {
        sent.push(await request.json())
        return HttpResponse.json([])
      }),
    )
    renderApp(PATH)
    const block = await screen.findByRole('region', { name: 'Trackers' })
    expect(block).toHaveTextContent('Save Mira')
    expect(block).toHaveTextContent('2 days, 6 hours left')
    expect(block).toHaveTextContent('Time is up')
    expect(within(block).getByRole('meter', { name: 'Progress' })).toHaveAttribute('aria-valuetext', '2 / 5')
    await userEvent.click(within(block).getByRole('button', { name: 'Remove tracker Noon' }))
    await userEvent.click(within(block).getByRole('button', { name: 'Add tracker' }))
    const dialog = await screen.findByRole('dialog', { name: 'A new tracker' })
    await userEvent.type(within(dialog).getByRole('textbox', { name: 'Name' }), 'Find the Key')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Add tracker' }))
    await waitFor(() =>
      expect(sent).toEqual([
        { type: 'tracker', action: 'remove', tracker_id: 'noon' },
        { type: 'tracker', action: 'add', name: 'Find the Key', kind: 'countdown', description: '', minutes: 4320 },
      ]),
    )
  })

  test('[FP-140] shows a skeleton while loading and the error with its request id', async () => {
    server.use(http.get(api('/campaigns/:id/scene'), () => problem(404, 'not_found', 'req-scene')))
    renderApp(PATH)
    expect(screen.getByText('Loading…')).toBeInTheDocument()
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Not found.')
    expect(alert).toHaveTextContent('Request ID: req-scene')
  })

  test('[FP-001] [FP-016] a turn streams its phase, roll and paragraphs, then shows the final state', async () => {
    renderApp(PATH)
    const source = await startTurn()
    expect(posted[0]?.text).toBe('I look around.')
    expect(posted[0]?.client_turn_id).toMatch(/^[0-9a-f-]{36}$/)
    expect(source.url).toBe(`/api/v1${PATH}/turns/${posted[0]?.client_turn_id}/events`)
    expect(await input()).toHaveValue('')

    act(() => source.emit('status', { phase: 'rolling' }))
    expect(await screen.findByText('Rolling…')).toBeInTheDocument()
    act(() => source.emit('roll', { check: 'perception', die: 7, total: 23, dc: 31, outcome: 'barely_failed' }))
    const live = await screen.findByRole('region', { name: 'Roll: perception' })
    expect(within(live).getByTestId('roll-die')).toHaveTextContent('7')

    const announcer = document.querySelector('[aria-live="polite"]')
    act(() => source.emit('narration_delta', { text: 'Hedda points at the mill.' }))
    expect(await screen.findByText('Hedda points at the mill.')).toBeInTheDocument()
    expect(announcer).toBeEmptyDOMElement() // the paragraph is still being written
    act(() => source.emit('narration_delta', { text: '\n\nThe wheel' }))
    await waitFor(() => expect(announcer).toHaveTextContent('Hedda points at the mill.'))

    act(() => source.emit('turn_completed', { turn: record }))
    expect(await screen.findByText('The wheel creaks.')).toBeInTheDocument()
    expect(screen.queryByText('Rolling…')).not.toBeInTheDocument()
    expect(announcer).toHaveTextContent('The wheel creaks.')
    expect(source.closed).toBe(true)
    // the thrown die outlives the streamed turn: it waits for the player's "Continue"
    expect(document.body.querySelector('.dice-roll')).not.toBeNull()
  })

  test('[FP-003] "Continue" closes the thrown die for good, even while the turn is still running', async () => {
    renderApp(PATH)
    const source = await startTurn()
    vi.useFakeTimers({ toFake: ['requestAnimationFrame', 'cancelAnimationFrame', 'performance'] })
    try {
      act(() => source.emit('roll', { check: 'perception', die: 7, total: 23, dc: 31, outcome: 'barely_failed' }))
      act(() => vi.advanceTimersByTime(3000))
      fireEvent.click(screen.getByRole('button', { name: 'Continue' }))
      expect(document.body.querySelector('.dice-roll')).toBeNull()

      act(() => source.emit('narration_delta', { text: 'The mist thins.' }))
      expect(await screen.findByText('The mist thins.')).toBeInTheDocument()
      expect(document.body.querySelector('.dice-roll')).toBeNull()
    } finally {
      vi.useRealTimers()
    }
  })

  test('[FP-140] new narration does not scroll away from what the reader is reading; a button jumps to the end', async () => {
    renderApp(PATH)
    const story = await screen.findByRole('region', { name: 'Story so far' })
    // jsdom has no layout: a log 1000 px high in a 200 px window, scrolled up to the top
    let top = 0
    Object.defineProperty(story, 'scrollHeight', { configurable: true, get: () => 1000 })
    Object.defineProperty(story, 'clientHeight', { configurable: true, get: () => 200 })
    Object.defineProperty(story, 'scrollTop', { configurable: true, get: () => top, set: (v: number) => (top = v) })
    const source = await startTurn()
    top = 0 // the reader scrolls back up
    act(() => story.dispatchEvent(new Event('scroll')))
    act(() => source.emit('narration_delta', { text: 'A crow lands on the fence.\n\nIt' }))
    expect(await within(story).findByText('A crow lands on the fence.')).toBeInTheDocument()
    expect(top).toBe(0)
    await userEvent.click(screen.getByRole('button', { name: '↓ Jump to the end' }))
    expect(top).toBe(1000)
    expect(screen.queryByRole('button', { name: '↓ Jump to the end' })).not.toBeInTheDocument()
  })

  test('[FP-140] turns played before the page opened show their roll card and changes', async () => {
    afterTurn = true
    server.use(http.get(api('/campaigns/:id/turns'), () => HttpResponse.json([record])))
    renderApp(PATH)
    const card = await screen.findByRole('region', { name: 'Roll: perception' })
    expect(within(card).getByTestId('roll-total')).toHaveTextContent('23')
    expect(screen.getByText(/Copper Coin/)).toBeInTheDocument()
    expect(posted).toHaveLength(0)
  })

  test('[FP-140] a roll card goes with its own entry even when a narration repeats', async () => {
    afterTurn = true
    // the intro tells the same text as the turn: only the turn's own entry gets the card
    server.use(
      http.get(api('/campaigns/:id/history'), () =>
        HttpResponse.json([historyEntry({ content: NARRATION }), ...played.slice(1)]),
      ),
      http.get(api('/campaigns/:id/turns'), () => HttpResponse.json([record])),
    )
    renderApp(PATH)
    expect(await screen.findAllByRole('region', { name: 'Roll: perception' })).toHaveLength(1)
  })

  test('[FP-005] a waiting roll is worded in the UI language; the reason stays in the campaign language', async () => {
    renderApp(PATH)
    const source = await startTurn('<f> I look around.')
    act(() => source.emit('awaiting_input', { kind: 'roll', prompt: 'Es ist nicht offensichtlich.', subject: 'Wahrnehmung' }))
    expect(await screen.findByText('Roll a d20 yourself for Wahrnehmung (1–20)')).toBeInTheDocument()
    expect(screen.getByText('Es ist nicht offensichtlich.')).toHaveAttribute('lang', scene().language)
  })

  test('[FP-003] the roll card shows the values of the answer unchanged', async () => {
    renderApp(PATH)
    const source = await startTurn()
    act(() => source.emit('turn_completed', { turn: record }))
    const card = await screen.findByRole('region', { name: 'Roll: perception' })
    expect(within(card).getByTestId('roll-die')).toHaveTextContent('7')
    expect(within(card).getByTestId('roll-total')).toHaveTextContent('23')
    expect(within(card).getByTestId('roll-dc')).toHaveTextContent('31')
    expect(card).toHaveTextContent('skill 2, attribute 1, circumstances 0')
    expect(card).toHaveTextContent('Barely failed')
  })

  test('[FP-182] a spell cast in the turn shows with the mana the backend took; too little mana says so', async () => {
    record = turn({ spell: { spell_id: 'spark', name: 'Spark', effect_summary: 'Light.', cost: 10, cast: true } })
    renderApp(PATH)
    const source = await startTurn('I cast Spark.')
    act(() => source.emit('turn_completed', { turn: record }))
    expect(await screen.findByText('You cast Spark (10 mana).')).toBeInTheDocument()
  })

  test('[FP-182] a spell without enough mana is named as failed', async () => {
    record = turn({ spell: { spell_id: 'storm', name: 'Storm', effect_summary: 'Rain.', cost: 100, cast: false } })
    renderApp(PATH)
    const source = await startTurn('I cast Storm.')
    act(() => source.emit('turn_completed', { turn: record }))
    expect(await screen.findByText('Not enough mana for Storm (100 needed).')).toBeInTheDocument()
  })

  test('[FP-026] the changes are grouped and game-master knowledge stays hidden', async () => {
    renderApp(PATH)
    const source = await startTurn()
    act(() => source.emit('turn_completed', { turn: record }))
    const changes = await screen.findByRole('region', { name: 'What changed' })
    const groups = within(changes).getAllByRole('term').map((term) => term.textContent)
    expect(groups).toEqual(['Time', 'Inventory'])
    expect(changes).toHaveTextContent('10 minutes pass')
    expect(changes).toHaveTextContent('+1 Copper Coin')
    expect(changes).toHaveTextContent('Money: +2')
    expect(changes).not.toHaveTextContent('sealed door')
  })

  test('[FP-001] Shift+Enter breaks the line, Enter sends; nothing is sent while a turn runs', async () => {
    renderApp(PATH)
    const field = await input()
    await userEvent.type(field, 'I wait{Shift>}{Enter}{/Shift}and listen')
    expect(field).toHaveValue('I wait\nand listen')
    expect(posted).toHaveLength(0)
    await userEvent.type(field, '{Enter}')
    await waitFor(() => expect(posted).toHaveLength(1))
    await userEvent.type(field, 'again{Enter}')
    expect(posted).toHaveLength(1)
  })

  test('[FP-016] a reload during a turn follows it again and shows its final state', async () => {
    sessionStorage.setItem('running-turn:valley-days', JSON.stringify({ id: 't1', text: 'I look around.' }))
    renderApp(PATH)
    expect(await screen.findByText('I look around.')).toBeInTheDocument()
    const source = latestStream()
    expect(source.url).toBe(`/api/v1${PATH}/turns/t1/events`)
    act(() => source.breakOff()) // the stream breaks; the GET says the turn has finished
    expect(await screen.findByText('The wheel creaks.')).toBeInTheDocument()
    expect(sessionStorage.getItem('running-turn:valley-days')).toBeNull()
    expect(posted).toHaveLength(0)
  })

  test('[FP-017] cancelling keeps the typed text and says so', async () => {
    let cancelled = 0
    server.use(
      http.post(api('/campaigns/:id/turns/:tid/cancel'), () => {
        cancelled += 1
        record = turn({ status: 'failed', error: { code: 'cancelled', title: 'Cancelled' }, narration: '' })
        return HttpResponse.json(record)
      }),
    )
    renderApp(PATH)
    const source = await startTurn('I sneak away.')
    await userEvent.click(await screen.findByRole('button', { name: 'Cancel turn' }))
    expect(cancelled).toBe(1)
    act(() => source.emit('turn_failed', { code: 'cancelled', title: 'Cancelled' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Cancelled.')
    expect(await input()).toHaveValue('I sneak away.')
  })

  test('[FP-140] an AI outage keeps the text and offers a retry with the same text', async () => {
    let attempts = 0
    server.use(
      http.post(api('/campaigns/:id/turns'), async ({ request }) => {
        attempts += 1
        posted.push((await request.json()) as Schemas['TurnRequest'])
        return attempts === 1
          ? problem(503, 'ai_unavailable', 'req-ai')
          : HttpResponse.json(turn({ status: 'running' }), { status: 202 })
      }),
    )
    renderApp(PATH)
    await userEvent.type(await input(), 'I knock.{Enter}')
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('The AI cannot be reached right now. Your input is kept.')
    expect(alert).toHaveTextContent('Request ID: req-ai')
    expect(await input()).toHaveValue('I knock.')
    await userEvent.click(within(alert).getByRole('button', { name: 'Try again' }))
    await waitFor(() => expect(posted.map((p) => p.text)).toEqual(['I knock.', 'I knock.']))
  })

  test('[FP-064] an exit is an action: the backend moves and the scene follows', async () => {
    const moves: unknown[] = []
    const mill = scene({ location: { ...scene().location, id: 'old-mill', name: 'Old Mill' }, exits: [] })
    server.use(
      http.post(api('/campaigns/:id/move'), async ({ request }) => {
        moves.push(await request.json())
        return HttpResponse.json(mill)
      }),
      http.get(api('/campaigns/:id/scene'), () => HttpResponse.json(moves.length ? mill : scene())),
    )
    renderApp(PATH)
    await userEvent.click(await screen.findByRole('button', { name: /To Old Mill/ }))
    expect(await screen.findByRole('heading', { name: 'Old Mill' })).toBeInTheDocument()
    expect(moves).toEqual([{ exit_id: 'to-mill' }])
    expect(screen.getByText('No way leads on from here.')).toBeInTheDocument()
  })

  test('[TI-14] a move into unexplored land shows its step and can be stopped; nothing changes', async () => {
    let url = ''
    server.use(
      http.post(api('/campaigns/:id/move'), async ({ request }) => {
        url = request.url
        await delay('infinite')
        return HttpResponse.json(scene())
      }),
    )
    renderApp(PATH)
    await userEvent.click(await screen.findByRole('button', { name: /To Old Mill/ }))
    await waitFor(() => expect(url).toMatch(/progress_id=[0-9a-f-]{36}/))
    const progress = latestStream()
    expect(progress.url).toBe(`/api/v1/progress/${new URL(url).searchParams.get('progress_id')}/events`)
    act(() => progress.emit('progress', { step: 'location', name: 'Old Mill' }))
    expect(await screen.findByText('Discovering Old Mill…')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Stop travelling' }))
    await waitFor(() => expect(screen.queryByText('Discovering Old Mill…')).not.toBeInTheDocument())
    expect(progress.closed).toBe(true)
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: /To Old Mill/ })).toBeEnabled()
  })

  test('[FP-020] a waiting quest offer blocks the move; it is answered in the dialog', async () => {
    const answers: unknown[] = []
    const rewards = { xp: 0, currency: 0, items: [], faction_reputation: {}, dispositions: [] }
    let offers = [{ id: 'q1', name: 'Lost Lamb', description: 'Find the lamb.', objectives: [], rewards }]
    server.use(
      http.post(api('/campaigns/:id/move'), () =>
        HttpResponse.json(
          { title: 'Choice pending', status: 409, code: 'pending_choice', detail: 'quest_offer: answer the quest offers' },
          { status: 409 },
        ),
      ),
      http.get(api('/campaigns/:id/quest-offers'), () => HttpResponse.json(offers)),
      http.post(api('/campaigns/:id/quest-offers/:qid'), async ({ request, params }) => {
        answers.push({ quest: params.qid, ...((await request.json()) as object) })
        offers = []
        return HttpResponse.json(offers)
      }),
    )
    renderApp(PATH)
    // a waiting offer opens the dialog by itself once; closed, a blocked move opens it again
    await screen.findByRole('dialog', { name: 'A choice is waiting' })
    await userEvent.keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    await userEvent.click(await screen.findByRole('button', { name: /To Old Mill/ }))
    const dialog = await screen.findByRole('dialog', { name: 'A choice is waiting' })
    expect(dialog).toHaveTextContent('Answer the quest offers before you go on.')
    await userEvent.click(await within(dialog).findByRole('button', { name: 'Accept' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(answers).toEqual([{ quest: 'q1', accept: true }])
  })

  test('[FP-020] a quest the story offers opens the dialog to accept or decline it', async () => {
    const answers: unknown[] = []
    const rewards = { xp: 0, currency: 0, items: [], faction_reputation: {}, dispositions: [] }
    let offers: object[] = []
    server.use(
      http.get(api('/campaigns/:id/quest-offers'), () => HttpResponse.json(offers)),
      http.post(api('/campaigns/:id/quest-offers/:qid'), async ({ request, params }) => {
        answers.push({ quest: params.qid, ...((await request.json()) as object) })
        offers = []
        return HttpResponse.json(offers)
      }),
    )
    renderApp(PATH)
    const source = await startTurn()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    offers = [{ id: 'q1', name: 'Lost Lamb', description: 'Find the lamb.', objectives: [], rewards }]
    act(() => source.emit('turn_completed', { turn: record }))
    const dialog = await screen.findByRole('dialog', { name: 'A choice is waiting' })
    expect(await within(dialog).findByText('Lost Lamb')).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Accept' })).toBeInTheDocument()
    await userEvent.click(within(dialog).getByRole('button', { name: 'Decline' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(answers).toEqual([{ quest: 'q1', accept: false }])
  })

  test('[FP-020] [FP-034] a turn blocked by a level-up opens the ability choice; afterwards the turn goes through', async () => {
    const options = ['Iron Lungs', 'Night Eyes', 'Calm Mind'].map((name) => ({
      name,
      description: `${name}.`,
      short_description: '',
      type: 'Passive',
    }))
    let pending: Schemas['Selection'] | null = {
      level: 2,
      required: 3,
      options_per_level: 3,
      options,
      options_ready: true,
      options_to_generate: 3,
      forget: false,
    }
    let blocked = true
    server.use(
      http.post(api('/campaigns/:id/turns'), async ({ request }) => {
        const body = (await request.json()) as Schemas['TurnRequest']
        posted.push(body)
        if (blocked)
          return HttpResponse.json(
            { title: 'Choice pending', status: 409, code: 'pending_choice', detail: 'ability_selection: choose abilities' },
            { status: 409 },
          )
        return HttpResponse.json(turn({ id: body.client_turn_id, status: 'running' }), { status: 202 })
      }),
      http.get(api('/campaigns/:id/player/ability-selection'), () => HttpResponse.json(pending)),
      http.post(api('/campaigns/:id/player/ability-selection'), () => {
        pending = null
        blocked = false
        return HttpResponse.json(scene().player)
      }),
    )
    renderApp(PATH)
    // S37: the pending choice opens by itself on load; closed, a blocked turn opens it again
    await userEvent.click(within(await screen.findByRole('dialog', { name: 'A choice is waiting' })).getByRole('button', { name: 'Close' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    await userEvent.type(await input(), 'I look around.{Enter}')
    const dialog = await screen.findByRole('dialog', { name: 'A choice is waiting' })
    expect(dialog).toHaveTextContent('Choose your new abilities before you go on.')
    // the options load after the dialog opens
    for (const name of ['Iron Lungs', 'Night Eyes', 'Calm Mind'])
      await userEvent.click(await within(dialog).findByRole('button', { name: new RegExp(`^${name}`) }))
    await userEvent.click(within(dialog).getByRole('button', { name: 'Learn these abilities' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())

    await userEvent.clear(await input())
    await userEvent.type(await input(), 'I look around.{Enter}')
    await waitFor(() => expect(posted).toHaveLength(2))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  test('[FP-042] an item in the scene is picked up into the inventory', async () => {
    const moves: unknown[] = []
    const helm = { thing: { id: 'iron-helm', name: 'Iron Helm', kind: 'item' }, count: 1 }
    server.use(
      http.get(api('/campaigns/:id/scene'), () =>
        HttpResponse.json(scene({ things: moves.length ? [] : [...scene().things, helm] } as Partial<Schemas['SceneView']>)),
      ),
      http.post(api('/campaigns/:id/things/:tid/move'), async ({ request, params }) => {
        moves.push({ thing: params.tid, ...((await request.json()) as object) })
        return HttpResponse.json(scene())
      }),
    )
    renderApp(PATH)
    await userEvent.click(await screen.findByRole('button', { name: 'Pick up Iron Helm' }))
    await waitFor(() => expect(screen.queryByText('Iron Helm')).not.toBeInTheDocument())
    expect(moves).toEqual([{ thing: 'iron-helm', target: { kind: 'actor', id: 'player' }, count: 1 }])
    // scenery stays where it is
    expect(screen.queryByRole('button', { name: 'Pick up Rain Barrel' })).not.toBeInTheDocument()
  })

  test('[NF-15] the campaign shows its world profile’s theme; the player may override it', async () => {
    const appDefault = document.documentElement.dataset.theme
    const [world, override] = themes.map((theme) => theme.id).filter((id) => id !== appDefault)
    server.use(http.get(api('/campaigns/:id/scene'), () => HttpResponse.json(scene({ ui_theme: world }))))
    const { router } = renderApp(PATH)
    await waitFor(() => expect(document.documentElement.dataset.theme).toBe(world))
    await userEvent.selectOptions(screen.getByLabelText('Theme for this campaign'), override ?? '')
    expect(document.documentElement.dataset.theme).toBe(override)
    expect(localStorage.getItem('campaign-theme:valley-days')).toBe(override)
    await act(() => router.navigate('/'))
    await waitFor(() => expect(document.documentElement.dataset.theme).toBe(appDefault))
  })

  test('[FP-156] on a phone, story and scene are two views to switch between', async () => {
    renderApp(PATH)
    const views = await screen.findByRole('navigation', { name: 'Adventure views' })
    const story = within(views).getByRole('button', { name: 'Story' })
    const sceneButton = within(views).getByRole('button', { name: 'Scene' })
    expect(story).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByRole('complementary', { name: 'Scene' })).toHaveClass('hidden')
    await userEvent.click(sceneButton)
    expect(sceneButton).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByRole('complementary', { name: 'Scene' })).not.toHaveClass('hidden')
    expect(screen.getByRole('region', { name: 'Story' })).toHaveClass('hidden')
  })
})

describe('text effects', () => {
  test('[NF-15] paragraphs that were there when the page opened appear without an effect', async () => {
    renderApp(PATH)
    const intro = await screen.findByText('Morning mist lies on the Village Green.')
    expect(intro.className).not.toMatch(/effect-text/)
  })
})

describe('abilities panel (legacy player_abilities_modal_ui)', () => {
  const ability = (name: string, type: string) => ({ name, description: `${name}, long.`, short_description: `${name}, short.`, type, level: 1 })
  const withAbilities = () =>
    server.use(
      http.get(api('/campaigns/:id/scene'), () =>
        HttpResponse.json(
          scene({
            player: { id: 'player', name: 'Ash', health: 10, attributes: {}, abilities: [ability('Quick Draw', 'Active'), ability('Thick Skin', 'Passive')] },
          } as unknown as Partial<Schemas['SceneView']>),
        ),
      ),
    )

  test('[FP-034] known abilities show as cards by type; a click puts [Name] at the cursor', async () => {
    withAbilities()
    renderApp(PATH)
    const box = (await input()) as HTMLTextAreaElement
    await userEvent.type(box, 'I use  now.')
    box.setSelectionRange(6, 6)
    await userEvent.click(screen.getByRole('button', { name: 'Abilities' }))
    const panel = await screen.findByRole('dialog', { name: 'Your abilities and spells' })
    expect(within(panel).getByRole('heading', { name: 'Active' })).toBeInTheDocument()
    expect(within(panel).getByRole('heading', { name: 'Passive' })).toBeInTheDocument()
    await userEvent.click(within(panel).getByRole('button', { name: /^Quick Draw/ }))
    expect(box).toHaveValue('I use [Quick Draw] now.')
  })

  test('[FP-182] learned spells show in the panel with their cost; a click names one, too little mana blocks it', async () => {
    const spell = (id: string, name: string) => ({ id, name, description: `${name}.`, mana_usage: 'low', effect_summary: `${name} happens.` })
    server.use(
      http.get(api('/campaigns/:id/scene'), () =>
        HttpResponse.json(
          scene({
            player: { id: 'player', name: 'Ash', health: 10, attributes: {}, abilities: [] },
            spells: [
              { spell: spell('spark', 'Spark'), cost: 10, affordable: true },
              { spell: spell('storm', 'Storm'), cost: 50, affordable: false },
            ],
          } as unknown as Partial<Schemas['SceneView']>),
        ),
      ),
    )
    renderApp(PATH)
    const box = (await input()) as HTMLTextAreaElement
    await userEvent.click(screen.getByRole('button', { name: 'Abilities' }))
    const panel = await screen.findByRole('dialog', { name: 'Your abilities and spells' })
    expect(within(panel).getByRole('heading', { name: 'Spells' })).toBeInTheDocument()
    const storm = within(panel).getByRole('button', { name: /^Storm/ })
    expect(storm).toHaveAttribute('aria-disabled', 'true')
    expect(storm).toHaveTextContent('Not enough mana')
    await userEvent.click(storm)
    expect(box).toHaveValue('')
    const spark = within(panel).getByRole('button', { name: /^Spark/ })
    expect(spark).toHaveTextContent('Costs 10 mana')
    await userEvent.click(spark)
    expect(box).toHaveValue('[Spark]')
  })

  test('[FP-034] "a" opens the panel, but not while typing', async () => {
    withAbilities()
    renderApp(PATH)
    const box = await input()
    await userEvent.type(box, 'a')
    expect(screen.queryByRole('dialog', { name: 'Your abilities and spells' })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('heading', { level: 1 }))
    box.blur()
    await userEvent.keyboard('a')
    expect(await screen.findByRole('dialog', { name: 'Your abilities and spells' })).toBeInTheDocument()
  })
})

describe('action suggestions', () => {
  test('[FP-015] three suggestions come from the backend; choosing one plays it as the turn', async () => {
    let asked = 0
    server.use(
      http.post(api('/campaigns/:id/action-suggestions'), () => {
        asked += 1
        return HttpResponse.json({ actions: ['Ask Hedda about the mill.', 'Follow the river.', 'Rest on a bench.'] })
      }),
    )
    renderApp(PATH)
    await userEvent.click(await screen.findByRole('button', { name: 'Suggest actions' }))
    const dialog = await screen.findByRole('dialog', { name: 'Suggested actions' })
    const options = await within(dialog).findAllByRole('button', { name: /\.$/ })
    expect(options.map((b) => b.textContent)).toEqual(['Ask Hedda about the mill.', 'Follow the river.', 'Rest on a bench.'])
    await userEvent.click(options[1] as HTMLElement)
    await waitFor(() => expect(posted[0]?.text).toBe('Follow the river.'))
    expect(screen.queryByRole('dialog', { name: 'Suggested actions' })).not.toBeInTheDocument()
    expect(asked).toBe(1)
  })

  test('[FP-015] an AI outage says so and can be retried', async () => {
    let fail = true
    server.use(
      http.post(api('/campaigns/:id/action-suggestions'), () => {
        if (fail) {
          fail = false
          return problem(503, 'ai_unavailable', 'req-sug')
        }
        return HttpResponse.json({ actions: ['A.', 'B.', 'C.'] })
      }),
    )
    renderApp(PATH)
    await userEvent.click(await screen.findByRole('button', { name: 'Suggest actions' }))
    const dialog = await screen.findByRole('dialog', { name: 'Suggested actions' })
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('The AI cannot be reached right now.')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Try again' }))
    expect(await within(dialog).findByRole('button', { name: 'B.' })).toBeInTheDocument()
  })

  test('[FP-158] the completion sound plays only when switched on in the settings', async () => {
    const chimes = vi.fn()
    class FakeAudio {
      currentTime = 0
      destination = {}
      constructor() {
        chimes()
      }
      createOscillator = () => ({ frequency: { value: 0 }, connect: (node: unknown) => node, start: () => undefined, stop: () => undefined })
      createGain = () => ({ gain: { setValueAtTime: () => undefined, exponentialRampToValueAtTime: () => undefined }, connect: (node: unknown) => node })
      close = () => Promise.resolve()
    }
    vi.stubGlobal('AudioContext', FakeAudio)
    renderApp(PATH)
    let source = await startTurn()
    act(() => source.emit('turn_completed', { turn: record }))
    expect(await screen.findByText('The wheel creaks.')).toBeInTheDocument()
    expect(chimes).not.toHaveBeenCalled()

    localStorage.setItem('completion-sound', 'on')
    posted = []
    source = await startTurn('I listen.')
    act(() => source.emit('turn_completed', { turn: record }))
    await waitFor(() => expect(chimes).toHaveBeenCalledTimes(1))
    vi.unstubAllGlobals()
  })

  test('[FP-026] rejected proposals show only with the debug details switched on', async () => {
    record = turn({ rejected: [{ change: { type: 'currency', amount: -99 }, code: 'currency_below_zero', reason: 'not enough money' }] })
    localStorage.setItem('debug-details', 'on')
    renderApp(PATH)
    const source = await startTurn()
    act(() => source.emit('turn_completed', { turn: record }))
    const debug = await screen.findByRole('region', { name: 'Debug: 1 rejected proposal' })
    expect(debug).toHaveTextContent('currency_below_zero — not enough money')
    expect(debug).toHaveTextContent('"amount":-99')
  })
})

describe('carrying capacity in the scene', () => {
  test('the load stays out of the scene while the player is not overloaded', async () => {
    server.use(http.get(api('/campaigns/:id/scene'), () => HttpResponse.json(scene())))
    renderApp(PATH)
    await screen.findByRole('meter', { name: 'Your health' })
    expect(screen.queryByRole('meter', { name: 'Load' })).not.toBeInTheDocument()
  })

  test('an overloaded player sees the load in the scene', async () => {
    server.use(
      http.get(api('/campaigns/:id/scene'), () =>
        HttpResponse.json(scene({ load: { carried: 70, capacity: 50, overloaded: true } } as unknown as Partial<Schemas['SceneView']>)),
      ),
    )
    renderApp(PATH)
    expect(await screen.findByText('Overloaded: 70 kg of 50 kg')).toBeInTheDocument()
  })
})
