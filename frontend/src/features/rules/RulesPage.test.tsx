import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { beforeEach, describe, expect, test } from 'vitest'
import { api, problem, renderApp, server } from '../../test/renderApp'

const PATH = '/campaigns/valley-days/rules'

// ponytail: a slice of `CampaignRules`; the form renders whatever shape the backend sends
const rules = () => ({
  game_master_mode: false,
  rp_mode: false,
  max_minutes_per_turn: 1440,
  starting_reputation: [-80, 20],
  checks: { max_circumstance_total: 10, outcome_margins: { success: '3', failure: '-3' } },
  npc_turns: { enabled: false, max_friendly: 1, max_hostile: 1, frequency: 0.3 },
  spells: { cost_formula: 'baseCost * level', base_costs: { low: 10, medium: 25, high: 50 } },
})

let saved: unknown[] = []
let guidance = 'Keep it gentle.'

beforeEach(() => {
  saved = []
  guidance = 'Keep it gentle.'
  server.use(
    http.get(api('/campaigns/:id/rules'), () => HttpResponse.json(rules())),
    http.put(api('/campaigns/:id/rules'), async ({ request }) => {
      const body = await request.json()
      saved.push(body)
      return HttpResponse.json(body)
    }),
    http.get(api('/campaigns/:id/player/prompt-guidance'), () => HttpResponse.json({ text: guidance })),
    http.put(api('/campaigns/:id/player/prompt-guidance'), async ({ request }) => {
      guidance = ((await request.json()) as { text: string }).text
      return HttpResponse.json({ text: guidance })
    }),
  )
})

describe('Rules & display', () => {
  test('[FP-151] [FP-105] every rule is shown by its type and saved as a whole', async () => {
    renderApp(PATH)
    const form = await screen.findByRole('form', { name: 'Rules of this campaign' })
    await userEvent.click(within(form).getByRole('checkbox', { name: 'Game master mode' }))
    const checks = within(form).getByRole('group', { name: 'Checks' })
    const total = within(checks).getByLabelText('Highest total of circumstances')
    await userEvent.clear(total)
    await userEvent.type(total, '12')
    expect(within(checks).getByLabelText('Success')).toHaveValue('3')
    const formula = within(form).getByLabelText('Cost formula')
    await userEvent.clear(formula)
    await userEvent.type(formula, 'baseCost * level * 2')
    expect(within(form).getByRole('group', { name: 'Starting reputation' })).toBeInTheDocument()
    await userEvent.click(within(form).getByRole('button', { name: 'Save rules' }))
    await waitFor(() => expect(saved).toHaveLength(1))
    expect(saved[0]).toMatchObject({
      game_master_mode: true,
      checks: { max_circumstance_total: 12 },
      spells: { cost_formula: 'baseCost * level * 2' },
      starting_reputation: [-80, 20],
    })
    expect(await screen.findByText('The rules are saved.')).toBeInTheDocument()
  }, 20_000)

  test('[FP-167] pure role-play (legacy /rp) is a switch on this page', async () => {
    renderApp(PATH)
    const form = await screen.findByRole('form', { name: 'Rules of this campaign' })
    await userEvent.click(within(form).getByRole('checkbox', { name: 'Pure role-play (no checks, events or NPC turns)' }))
    await userEvent.click(within(form).getByRole('button', { name: 'Save rules' }))
    await waitFor(() => expect(saved).toHaveLength(1))
    expect(saved[0]).toMatchObject({ rp_mode: true })
  }, 20_000)

  test('[FP-151] a refused value shows at its field', async () => {
    server.use(
      http.put(api('/campaigns/:id/rules'), () =>
        HttpResponse.json(
          {
            type: 'about:blank',
            title: 'Validation failed',
            status: 422,
            code: 'validation_error',
            request_id: 'req-r',
            errors: [{ loc: ['body', 'npc_turns', 'frequency'], msg: 'Input should be less than or equal to 1', type: 'less_than_equal' }],
          },
          { status: 422 },
        ),
      ),
    )
    renderApp(PATH)
    const form = await screen.findByRole('form', { name: 'Rules of this campaign' })
    await userEvent.click(within(form).getByRole('button', { name: 'Save rules' }))
    expect(await within(form).findByRole('alert')).toHaveTextContent('Please check your input.')
    const frequency = within(within(form).getByRole('group', { name: 'NPC turns' })).getByLabelText('Chance per turn')
    expect(frequency).toHaveAttribute('aria-invalid', 'true')
  })

  test('[FP-025] the guidance for the narrator is saved', async () => {
    renderApp(PATH)
    const field = await screen.findByLabelText('Notes for the narrator')
    await waitFor(() => expect(field).toHaveValue('Keep it gentle.'))
    await userEvent.clear(field)
    await userEvent.type(field, 'More humour.')
    await userEvent.click(screen.getByRole('button', { name: 'Save notes' }))
    await waitFor(() => expect(guidance).toBe('More humour.'))
  })

  test('[NF-15] the display of the campaign is chosen here too', async () => {
    renderApp(PATH)
    expect(await screen.findByLabelText('Theme for this campaign')).toBeInTheDocument()
  })

  test('[FP-151] a failed load shows its request id', async () => {
    server.use(http.get(api('/campaigns/:id/rules'), () => problem(500, 'internal_error', 'req-rules')))
    renderApp(PATH)
    expect(await screen.findByText('Request ID: req-rules')).toBeInTheDocument()
  })
})
