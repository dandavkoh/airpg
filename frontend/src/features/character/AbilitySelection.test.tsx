import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { beforeEach, describe, expect, test } from 'vitest'
import type { components } from '../../api/schema'
import { api, problem, renderApp, server } from '../../test/renderApp'

type Selection = components['schemas']['Selection']
type Choice = components['schemas']['AbilityChoice']

const option = (name: string, type = 'Passive') => ({
  name,
  description: `${name}, learned on the road.`,
  short_description: '',
  type,
})

const NAMES = ['Iron Lungs', 'Night Eyes', 'Steady Hands', 'Wolf Tongue', 'Long Stride', 'Calm Mind']

const selection = (level: number, ready: boolean, overrides: Partial<Selection> = {}): Selection => ({
  level,
  required: 3,
  options_per_level: 6,
  options: ready ? NAMES.map((name) => option(`${name} ${level}`)) : [],
  options_ready: ready,
  forget: false,
  options_to_generate: 6,
  ...overrides,
})

/** Levels 2 and 3 wait; the backend answers like the real one: options per level, then the next level. */
let pending: Selection[] = []
let chosen: Choice[] = []
let generated = 0

beforeEach(() => {
  pending = [selection(2, false), selection(3, false)]
  chosen = []
  generated = 0
  server.use(
    http.get(api('/campaigns/:id/player/ability-selection'), () => HttpResponse.json(pending[0] ?? null)),
    http.post(api('/campaigns/:id/player/ability-selection/options'), () => {
      generated += 1
      const [first, ...rest] = pending
      if (first) pending = [selection(first.level, true), ...rest]
      return HttpResponse.json(pending[0])
    }),
    http.post(api('/campaigns/:id/player/ability-selection'), async ({ request }) => {
      chosen.push((await request.json()) as Choice)
      pending = pending.slice(1)
      return HttpResponse.json({ id: 'player', name: 'Ash', health: 10, attributes: {} })
    }),
  )
})

// S37: a pending choice opens its dialog by itself when the campaign loads
const openFromSheet = async () => {
  renderApp('/campaigns/valley-days/character')
  // opened after the selection query answers: give the full parallel run time
  return screen.findByRole('dialog', { name: 'A choice is waiting' }, { timeout: 5000 })
}

const pick = async (dialog: HTMLElement, ...names: string[]) => {
  for (const name of names) await userEvent.click(within(dialog).getByRole('button', { name: new RegExp(`^${name}`) }))
}

describe('ability selection', () => {
  test('[FP-034] options are created first, then exactly three are chosen, level after level', async () => {
    const dialog = await openFromSheet()
    expect(dialog).toHaveTextContent('You reached level 2. Choose 3 new abilities')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Create the options' }))
    expect(await within(dialog).findByRole('heading', { name: 'Level 2' })).toBeInTheDocument()
    expect(within(dialog).getAllByRole('button', { pressed: false })).toHaveLength(6)
    expect(within(dialog).getByText('Iron Lungs 2')).toHaveAttribute('lang', 'en')
    await pick(dialog, 'Iron Lungs 2', 'Night Eyes 2', 'Calm Mind 2')
    expect(within(dialog).getByRole('status')).toHaveTextContent('3 of 3 chosen')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Learn these abilities' }))

    // the next level follows at once, with nothing chosen yet
    await userEvent.click(await within(dialog).findByRole('button', { name: 'Create the options' }))
    expect(await within(dialog).findByRole('heading', { name: 'Level 3' })).toBeInTheDocument()
    expect(within(dialog).queryAllByRole('button', { pressed: true })).toHaveLength(0)
    await pick(dialog, 'Wolf Tongue 3', 'Long Stride 3', 'Steady Hands 3')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Learn these abilities' }))

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(chosen).toEqual([
      { level: 2, selected: ['Iron Lungs 2', 'Night Eyes 2', 'Calm Mind 2'], declined: [], forgotten: [] },
      { level: 3, selected: ['Wolf Tongue 3', 'Long Stride 3', 'Steady Hands 3'], declined: [], forgotten: [] },
    ])
    expect(generated).toBe(2)
    expect(screen.queryByText(/waits for its abilities/)).not.toBeInTheDocument()
  })

  test('[FP-034] the wrong number cannot be sent', async () => {
    pending = [selection(2, true)]
    const dialog = await openFromSheet()
    await pick(dialog, 'Iron Lungs 2', 'Night Eyes 2')
    const submit = within(dialog).getByRole('button', { name: 'Learn these abilities' })
    expect(submit).toHaveAttribute('aria-disabled', 'true')
    await userEvent.click(submit)
    expect(within(dialog).getByRole('status')).toHaveTextContent('Choose exactly 3 abilities first.')
    await pick(dialog, 'Steady Hands 2', 'Wolf Tongue 2')
    expect(within(dialog).getByRole('status')).toHaveTextContent('4 of 3 chosen')
    await userEvent.click(submit)
    expect(chosen).toEqual([])
  })

  test('[FP-034] a level-up that owes fewer abilities asks only for those, and nothing starts chosen', async () => {
    pending = [selection(2, true, { required: 2 })]
    const dialog = await openFromSheet()
    expect(within(dialog).getByRole('button', { name: /^Iron Lungs 2/ })).toHaveAttribute('aria-pressed', 'false')
    expect(within(dialog).getByRole('status')).toHaveTextContent('0 of 2 chosen')
  })

  test('[FP-034] a 422 of the backend is shown in the dialog and the choice is kept', async () => {
    pending = [selection(2, true)]
    server.use(
      http.post(api('/campaigns/:id/player/ability-selection'), () =>
        HttpResponse.json(
          { title: 'Invalid action', status: 422, code: 'invalid_action', detail: 'unknown_option: not an option' },
          { status: 422 },
        ),
      ),
    )
    const dialog = await openFromSheet()
    await pick(dialog, 'Iron Lungs 2', 'Night Eyes 2', 'Calm Mind 2')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Learn these abilities' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('One of the abilities is not an option any more.')
    expect(within(dialog).getAllByRole('button', { pressed: true })).toHaveLength(3)
  })

  test('[FP-034] an AI outage while creating the options says so and can be retried', async () => {
    let fail = true
    server.use(
      http.post(api('/campaigns/:id/player/ability-selection/options'), () => {
        if (fail) {
          fail = false
          return problem(503, 'ai_unavailable', 'req-ai')
        }
        pending = [selection(2, true)]
        return HttpResponse.json(pending[0])
      }),
    )
    const dialog = await openFromSheet()
    await userEvent.click(within(dialog).getByRole('button', { name: 'Create the options' }))
    const alert = await within(dialog).findByRole('alert')
    expect(alert).toHaveTextContent('The AI cannot be reached right now.')
    expect(alert).toHaveTextContent('Request ID: req-ai')
    await userEvent.click(within(alert).getByRole('button', { name: 'Try again' }))
    expect(await within(dialog).findByRole('heading', { name: 'Level 2' })).toBeInTheDocument()
  })

  test('[FP-034] without a pending level the sheet offers no choice', async () => {
    pending = []
    renderApp('/campaigns/valley-days/character')
    expect(await screen.findByRole('heading', { name: 'Ash', level: 1 })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Choose abilities' })).not.toBeInTheDocument()
  })
})

describe('ability selection, complete (S37)', () => {
  test('[FP-034] the dialog opens by itself on load, and again from the sheet after closing it', async () => {
    const dialog = await openFromSheet()
    await userEvent.click(within(dialog).getByRole('button', { name: 'Close' }))
    expect(await screen.findByText('Your level-up to level 2 waits for new abilities. Turns are paused until you choose.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Choose abilities' }))
    expect(await screen.findByRole('dialog', { name: 'A choice is waiting' })).toBeInTheDocument()
  })

  test('[FP-034] an option is declined explicitly: marked, not choosable, and sent as declined', async () => {
    pending = [selection(2, true)]
    const dialog = await openFromSheet()
    await userEvent.click(within(dialog).getByRole('button', { name: 'Decline Wolf Tongue 2' }))
    const declined = within(dialog).getByRole('button', { name: /^Wolf Tongue 2/ })
    expect(declined).toHaveAttribute('aria-disabled', 'true')
    expect(declined).toHaveTextContent('Declined')
    await pick(dialog, 'Wolf Tongue 2')
    expect(declined).toHaveAttribute('aria-pressed', 'false')
    await pick(dialog, 'Iron Lungs 2', 'Night Eyes 2', 'Calm Mind 2')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Learn these abilities' }))
    await waitFor(() => expect(chosen).toHaveLength(1))
    expect(chosen[0]).toEqual({ level: 2, selected: ['Iron Lungs 2', 'Night Eyes 2', 'Calm Mind 2'], declined: ['Wolf Tongue 2'], forgotten: [] })
  })

  test('[FP-034] cards name their type with text and symbol and show short and long description', async () => {
    pending = [
      selection(2, true, {
        options: [
          { name: 'Quick Draw', description: 'Draw before anyone else in a duel.', short_description: 'Fast hands.', type: 'Active' },
          { name: 'Thick Skin', description: 'Shrug off small cuts.', short_description: '', type: 'Passive' },
          { name: 'Last Stand', description: 'Rise once more when felled.', short_description: '', type: 'Triggered' },
        ],
      }),
    ]
    const dialog = await openFromSheet()
    const quick = within(dialog).getByRole('button', { name: /^Quick Draw/ })
    expect(quick).toHaveTextContent('Active')
    expect(quick).toHaveTextContent('Fast hands.')
    expect(quick).toHaveTextContent('Draw before anyone else in a duel.')
    expect(within(dialog).getByRole('button', { name: /^Thick Skin/ })).toHaveTextContent('Passive')
    expect(within(dialog).getByRole('button', { name: /^Last Stand/ })).toHaveTextContent('Triggered')
    expect(within(dialog).getAllByTestId('ability-type-symbol')).toHaveLength(3)
  })

  test('[FP-034] the dialog reports its status in a live region', async () => {
    const dialog = await openFromSheet()
    const status = within(dialog).getByRole('status')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Create the options' }))
    await waitFor(() => expect(status).toHaveTextContent('0 of 3 chosen'))
    await pick(dialog, 'Iron Lungs 2')
    expect(status).toHaveTextContent('1 of 3 chosen')
    await pick(dialog, 'Night Eyes 2', 'Calm Mind 2')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Learn these abilities' }))
    await waitFor(() => expect(within(dialog).getByRole('status')).toHaveTextContent('Learned. Your abilities grow with you.'))
  })
})

describe('ability selection at the limit', () => {
  test('[FP-034] each new ability forgets a known one; keeping them all is allowed too', async () => {
    pending = [selection(4, true, { forget: true })]
    const dialog = await openFromSheet()
    expect(dialog).toHaveTextContent('Pick up to 3 of 6 and forget one known ability for each')
    await pick(dialog, 'Iron Lungs 4')
    const submit = within(dialog).getByRole('button', { name: 'Learn these abilities' })
    expect(submit).toHaveAttribute('aria-disabled', 'true')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Forget Trail Sense' }))
    expect(within(dialog).getByRole('status')).toHaveTextContent('1 new, 1 to forget')
    await userEvent.click(submit)
    await waitFor(() => expect(chosen).toHaveLength(1))
    expect(chosen[0]).toEqual({ level: 4, selected: ['Iron Lungs 4'], declined: [], forgotten: ['Trail Sense'] })
  })
})
