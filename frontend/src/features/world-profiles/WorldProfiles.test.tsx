import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { beforeEach, describe, expect, test } from 'vitest'
import type { components } from '../../api/schema'
import { api, calendarView, problem, renderApp, server } from '../../test/renderApp'

type Schemas = components['schemas']

const calendar = (): Schemas['Calendar'] =>
  ({
    year_name: '',
    months: [
      { name: 'Thaw', days: 31, season: 0 },
      { name: 'Mud', days: 28, season: 0 },
    ],
    weekdays: ['Moonday'],
    seasons: [{ name: 'Spring', description: '', start_month: 0, start_day: 1, day_length_minutes: 0, time_descriptions: [], vegetation: '', interior: '' }],
    holidays: [],
    segments: { dawn: 360, day: 480, dusk: 1080, night: 1200 },
  }) as Schemas['Calendar']

// ponytail: a world profile has ~45 fields; the editor sends back whatever it got
const entry = (id: string, name: string, builtin: boolean): Schemas['WorldProfileEntry'] =>
  ({
    builtin,
    calendar: calendar(),
    start_time: { day_index: 31, minute: 480 },
    character: null,
    profile: {
      id,
      name,
      language: 'en',
      description: 'A remote valley.',
      ui_theme: null,
      available_classes: ['Ranger'],
      available_races: [],
      default_skills: [],
      default_factions: [],
      custom_slop_words: [],
      module_slot_types: [{ id: 'module', label: 'Module', description: '' }],
      tonal_scale: {},
    },
  }) as unknown as Schemas['WorldProfileEntry']

let profiles: Schemas['WorldProfileEntry'][] = []
let saved: { method: string; id: string; body: Schemas['StartProfile'] }[] = []

beforeEach(() => {
  profiles = [entry('frontier-valley', 'Frontier Valley', true), entry('green-vales', 'Green Vales', false)]
  saved = []
  server.use(
    http.get(api('/world-profiles'), () => HttpResponse.json({ profiles })),
    http.get(api('/world-profiles/:id'), ({ params }) => {
      const found = profiles.find((p) => p.profile.id === params.id)
      return found ? HttpResponse.json(found) : problem(404, 'not_found')
    }),
    http.put(api('/world-profiles/:id'), async ({ request, params }) => {
      const body = (await request.json()) as Schemas['StartProfile']
      saved.push({ method: 'PUT', id: String(params.id), body })
      return HttpResponse.json({ ...body, builtin: false })
    }),
    http.post(api('/world-profiles'), async ({ request }) => {
      const body = (await request.json()) as Schemas['StartProfile']
      saved.push({ method: 'POST', id: body.profile.id, body })
      profiles = [...profiles, { ...body, builtin: false } as Schemas['WorldProfileEntry']]
      return HttpResponse.json({ ...body, builtin: false }, { status: 201 })
    }),
  )
})

const tab = (name: RegExp | string) => screen.findByRole('tab', { name })
// typing-heavy tests: in the full parallel run user-event alone takes several seconds
const LONG = { timeout: 20_000 }

describe('World profiles', () => {
  test('[FP-150] shipped profiles are read-only and can be copied; own ones can be edited and deleted', async () => {
    renderApp('/world-profiles')
    const shipped = await screen.findByRole('article', { name: 'Frontier Valley' })
    expect(within(shipped).getByText('Shipped')).toBeInTheDocument()
    expect(within(shipped).getByRole('link', { name: 'Copy Frontier Valley' })).toHaveAttribute(
      'href',
      '/world-profiles/new?from=frontier-valley',
    )
    expect(within(shipped).queryByRole('button', { name: /Delete/ })).not.toBeInTheDocument()
    expect(within(shipped).queryByRole('link', { name: /Edit/ })).not.toBeInTheDocument()
    const own = screen.getByRole('article', { name: 'Green Vales' })
    expect(within(own).getByRole('link', { name: 'Edit Green Vales' })).toHaveAttribute('href', '/world-profiles/green-vales')
  })

  test('[FP-150] the list shows loading, then an error with its request id', async () => {
    server.use(http.get(api('/world-profiles'), () => problem(500, 'internal_error', 'req-list')))
    renderApp('/world-profiles')
    expect(await screen.findByText('Loading…')).toBeInTheDocument()
    expect(await screen.findByRole('alert')).toHaveTextContent('Request ID: req-list')
  })

  test('[FP-150] deleting an own profile asks first and moves it to the trash', async () => {
    let deleted = ''
    server.use(
      http.delete(api('/world-profiles/:id'), ({ params }) => {
        deleted = String(params.id)
        profiles = profiles.filter((p) => p.profile.id !== params.id)
        return new HttpResponse(null, { status: 204 })
      }),
    )
    renderApp('/world-profiles')
    await userEvent.click(await screen.findByRole('button', { name: 'Delete Green Vales' }))
    const dialog = screen.getByRole('dialog', { name: 'Delete “Green Vales”?' })
    expect(dialog).toHaveTextContent('trash')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Move to trash' }))
    await waitFor(() => expect(screen.queryByRole('article', { name: 'Green Vales' })).not.toBeInTheDocument())
    expect(deleted).toBe('green-vales')
    expect(screen.getByRole('status')).toHaveTextContent('“Green Vales” is in the trash.')
  })

  test('[FP-150] a failed delete stays in the dialog with its request id', async () => {
    server.use(http.delete(api('/world-profiles/:id'), () => problem(409, 'conflict', 'req-del')))
    renderApp('/world-profiles')
    await userEvent.click(await screen.findByRole('button', { name: 'Delete Green Vales' }))
    const dialog = screen.getByRole('dialog')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Move to trash' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Request ID: req-del')
  })

  test('[FP-150] an own profile is edited across sections and saved with PUT', async () => {
    renderApp('/world-profiles/green-vales')
    expect(await screen.findByRole('heading', { level: 1, name: 'Edit “Green Vales”' })).toBeInTheDocument()
    const description = screen.getByLabelText('Description')
    await userEvent.clear(description)
    await userEvent.type(description, 'Hills and rivers.')
    await userEvent.click(await tab('Player'))
    const classes = screen.getByLabelText('Available classes')
    await userEvent.type(classes, '{Enter}Smith')
    await userEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await waitFor(() => expect(saved).toHaveLength(1))
    expect(saved[0]?.method).toBe('PUT')
    expect(saved[0]?.body.profile.description).toBe('Hills and rivers.')
    expect(saved[0]?.body.profile.available_classes).toEqual(['Ranger', 'Smith'])
    expect(await screen.findByRole('status')).toHaveTextContent('Saved “Green Vales”.')
  })

  test('[FP-150] a copy of a shipped profile gets its own name and is created with POST', async () => {
    const { router } = renderApp('/world-profiles/new?from=frontier-valley')
    expect(await screen.findByRole('heading', { level: 1, name: 'New world profile' })).toBeInTheDocument()
    const name = screen.getByLabelText('Name')
    expect(name).toHaveValue('Frontier Valley (copy)')
    await userEvent.clear(name)
    await userEvent.type(name, 'Grüne Täler')
    await userEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await waitFor(() => expect(saved[0]?.method).toBe('POST'))
    expect(saved[0]?.body.profile).toMatchObject({ id: 'grune-taler', name: 'Grüne Täler', description: 'A remote valley.' })
    await waitFor(() => expect(router.state.location.pathname).toBe('/world-profiles/grune-taler'))
  })

  test('[FP-150] "New profile" starts empty with the first profile\'s calendar and is created with POST', async () => {
    const { router } = renderApp('/world-profiles')
    await userEvent.click(await screen.findByRole('link', { name: 'New profile' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'New world profile' })).toBeInTheDocument()
    const name = screen.getByLabelText('Name')
    expect(name).toHaveValue('')
    await userEvent.type(name, 'Ashlands')
    await userEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await waitFor(() => expect(saved[0]?.method).toBe('POST'))
    expect(saved[0]?.body.profile).toMatchObject({ id: 'ashlands', name: 'Ashlands', description: '', available_classes: [] })
    expect(saved[0]?.body.calendar).toEqual(calendar())
    await waitFor(() => expect(router.state.location.pathname).toBe('/world-profiles/ashlands'))
  })

  test('[FP-150] field errors of the backend show at their field and mark their section', async () => {
    server.use(
      http.put(api('/world-profiles/:id'), () =>
        HttpResponse.json(
          {
            type: 'about:blank',
            title: 'Validation failed',
            status: 422,
            code: 'validation_error',
            request_id: 'req-422',
            errors: [{ loc: ['body', 'calendar', 'months', 1, 'days'], msg: 'Input should be greater than or equal to 1', type: 'greater_than_equal' }],
          },
          { status: 422 },
        ),
      ),
    )
    renderApp('/world-profiles/green-vales')
    await userEvent.click(await screen.findByRole('button', { name: 'Save profile' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Please check your input.')
    const calendarTab = await tab(/Calendar/)
    expect(calendarTab).toHaveAccessibleName('Calendar (needs attention)')
    await userEvent.click(calendarTab)
    const days = screen.getByLabelText('Days in month 2')
    expect(days).toHaveAttribute('aria-invalid', 'true')
    expect(days).toHaveAccessibleDescription('This value is too small.') // the UI's words, not Pydantic's
  })

  test('[FP-070] the calendar is edited: months, seasons by index, weekdays, holidays and day segments', LONG, async () => {
    renderApp('/world-profiles/green-vales')
    await userEvent.click(await tab('Calendar'))
    await userEvent.type(screen.getByLabelText('Year name'), 'Reed')
    await userEvent.click(screen.getByRole('button', { name: 'Add month' }))
    await userEvent.type(screen.getByLabelText('Name of month 3'), 'Bloom')
    await userEvent.clear(screen.getByLabelText('Days in month 3'))
    await userEvent.type(screen.getByLabelText('Days in month 3'), '30')
    await userEvent.click(screen.getByRole('button', { name: 'Add season' }))
    await userEvent.type(screen.getByLabelText('Name of season 2'), 'Summer')
    await userEvent.selectOptions(screen.getByLabelText('Season of month 3'), 'Summer')
    await userEvent.selectOptions(screen.getByLabelText('Start month of season 2'), 'Bloom')
    await userEvent.click(screen.getByRole('button', { name: 'Remove weekday 1' }))
    await userEvent.click(screen.getByRole('button', { name: 'Add weekday' }))
    await userEvent.type(screen.getByLabelText('Name of weekday 1'), 'Sunday')
    await userEvent.click(screen.getByRole('button', { name: 'Add holiday' }))
    await userEvent.type(screen.getByLabelText('Name of holiday 1'), 'Lantern Night')
    await userEvent.selectOptions(screen.getByLabelText('Month of holiday 1'), 'Mud')
    // jsdom cannot type into a time input piece by piece; browsers send whole values like this
    fireEvent.change(screen.getByLabelText('Dusk starts at'), { target: { value: '19:30' } })
    await userEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await waitFor(() => expect(saved).toHaveLength(1))
    const sent = saved[0]?.body.calendar
    expect(sent?.year_name).toBe('Reed')
    expect(sent?.months[2]).toEqual({ name: 'Bloom', days: 30, season: 1 })
    expect(sent?.seasons[1]).toMatchObject({ name: 'Summer', start_month: 2, start_day: 1 })
    expect(sent?.weekdays).toEqual(['Sunday'])
    expect(sent?.holidays?.[0]).toMatchObject({ name: 'Lantern Night', month: 1, day: 1 })
    expect(sent?.segments?.dusk).toBe(1170)
  })

  test('[FP-070] the start of a new game is chosen from the calendar', async () => {
    renderApp('/world-profiles/green-vales')
    await userEvent.click(await tab('Calendar'))
    await userEvent.selectOptions(screen.getByLabelText('Start month'), 'Thaw')
    await userEvent.selectOptions(screen.getByLabelText('Start day'), '3')
    await userEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await waitFor(() => expect(saved).toHaveLength(1))
    expect(saved[0]?.body.start_time).toEqual({ day_index: 2, minute: 480 })
  })

  test('[FP-070] the calendar is replaced by the default one or generated by the AI; an outage says so', async () => {
    const generated = { ...calendar(), months: [{ name: 'Ember', days: 40, season: 0 }] }
    let asked: Schemas['WorldProfile'] | undefined
    let failNext = true
    server.use(
      http.get(api('/world-profiles/calendar/default'), () =>
        HttpResponse.json({ ...calendar(), months: [{ name: 'January', days: 31, season: 0 }] }),
      ),
      http.post(api('/world-profiles/calendar/generate'), async ({ request }) => {
        asked = (await request.json()) as Schemas['WorldProfile']
        if (failNext) {
          failNext = false
          return problem(503, 'ai_unavailable', 'req-ai')
        }
        return HttpResponse.json(generated)
      }),
    )
    renderApp('/world-profiles/green-vales')
    await userEvent.click(await tab('Calendar'))
    await userEvent.click(screen.getByRole('button', { name: 'Use the Gregorian calendar' }))
    const firstMonth = () => screen.getByLabelText('Name of month 1')
    await waitFor(() => expect(firstMonth()).toHaveValue('January'))
    await userEvent.click(screen.getByRole('button', { name: 'Generate with the AI' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('The AI cannot be reached right now.')
    expect(asked?.name).toBe('Green Vales')
    expect(firstMonth()).toHaveValue('January')
    await userEvent.click(screen.getByRole('button', { name: 'Generate with the AI' }))
    await waitFor(() => expect(firstMonth()).toHaveValue('Ember'))
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  test('[FP-150] the AI fills a section after a free-text wish; the form keeps it until saved', async () => {
    let asked: { section: string; body: { profile: Schemas['WorldProfile']; instructions: string } } | undefined
    server.use(
      http.post(api('/world-profiles/generate/:section'), async ({ request, params }) => {
        const body = (await request.json()) as { profile: Schemas['WorldProfile']; instructions: string }
        asked = { section: String(params.section), body }
        return HttpResponse.json({
          ...body.profile,
          default_factions: [{ id: 'horde', name: 'Horde', short_description: 'Orcs.' }],
        })
      }),
    )
    renderApp('/world-profiles/green-vales')
    await userEvent.click(await tab('Factions'))
    await userEvent.click(screen.getByRole('button', { name: 'Fill in with the AI' }))
    const dialog = await screen.findByRole('dialog', { name: 'Fill in Factions with the AI' })
    await userEvent.type(within(dialog).getByLabelText('What should the AI keep in mind?'), 'The factions of WoW')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Generate' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(asked?.section).toBe('factions')
    expect(asked?.body).toMatchObject({ instructions: 'The factions of WoW', profile: { name: 'Green Vales' } })
    expect(screen.getByLabelText('Name of faction 1')).toHaveValue('Horde')
    await userEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await waitFor(() => expect(saved).toHaveLength(1))
    expect(saved[0]?.body.profile).toMatchObject({ id: 'green-vales', default_factions: [{ id: 'horde', name: 'Horde' }] })
  })

  test('[FP-150] factions with assets, relations and reputation tiers', LONG, async () => {
    renderApp('/world-profiles/green-vales')
    await userEvent.click(await tab('Factions'))
    await userEvent.click(screen.getByRole('button', { name: 'Add faction' }))
    await userEvent.type(screen.getByLabelText('Name of faction 1'), 'River Guild')
    await userEvent.click(screen.getByRole('button', { name: 'Add faction' }))
    await userEvent.type(screen.getByLabelText('Name of faction 2'), 'Hill Clans')
    const guild = screen.getByRole('group', { name: 'River Guild' })
    await userEvent.click(within(guild).getByRole('button', { name: 'Add asset' }))
    await userEvent.type(within(guild).getByLabelText('Name of asset 1'), 'Barges')
    await userEvent.click(within(guild).getByRole('button', { name: 'Add relation' }))
    await userEvent.selectOptions(within(guild).getByLabelText('Faction of relation 1'), 'Hill Clans')
    await userEvent.type(within(guild).getByLabelText('Status of relation 1'), 'rival')
    await userEvent.click(within(guild).getByRole('button', { name: 'Add reputation tier' }))
    await userEvent.type(within(guild).getByLabelText('Label of tier 1'), 'Trusted')
    await userEvent.clear(within(guild).getByLabelText('Threshold of tier 1'))
    await userEvent.type(within(guild).getByLabelText('Threshold of tier 1'), '50')
    await userEvent.type(within(guild).getByLabelText('Perks of tier 1'), 'Free passage')
    await userEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await waitFor(() => expect(saved).toHaveLength(1))
    const [first, second] = saved[0]?.body.profile.default_factions ?? []
    expect(second).toMatchObject({ id: 'hill-clans', name: 'Hill Clans' })
    expect(first).toMatchObject({
      id: 'river-guild',
      name: 'River Guild',
      assets: [{ name: 'Barges', type: '', description: '' }],
      relations: { 'hill-clans': { status: 'rival', notes: '' } },
      reputation_tiers: [{ threshold: 50, label: 'Trusted', perks: ['Free passage'], penalties: [] }],
    })
  })

  test('[FP-150] fields explain what they do, their range and their length limit', async () => {
    renderApp('/world-profiles/green-vales')
    const name = await screen.findByLabelText('Name')
    expect(name).toHaveAccessibleDescription(/Up to 200 characters\./)
    expect(name).toHaveAttribute('maxlength', '200')
    expect(screen.getByLabelText('World theme')).toHaveAttribute('maxlength', '10000')
    expect(screen.getByLabelText('World theme')).toHaveAccessibleDescription(/every scene.*Up to 10,000 characters\./)
    expect(screen.getByLabelText('Currency name')).toHaveAttribute('placeholder', 'silver piece')
    await userEvent.click(await tab('Story guidance'))
    expect(screen.getByLabelText('Idealism')).toHaveAccessibleDescription(/^1 grimdark .* 5 idealistic/)
    expect(screen.getByText(/one level from 1 to 5 per axis/)).toBeInTheDocument()
    await userEvent.click(await tab('Rules & modules'))
    expect(screen.getByText(/Items can have sockets that take modules/)).toBeInTheDocument()
    await userEvent.click(await tab('Factions'))
    await userEvent.click(screen.getByRole('button', { name: 'Add faction' }))
    expect(screen.getByLabelText('Violence level')).toHaveAccessibleDescription(/0 peaceful.*5 ruthless/)
    await userEvent.click(screen.getByRole('button', { name: 'Add reputation tier' }))
    expect(screen.getByLabelText('Threshold of tier 1')).toHaveAccessibleDescription(/−50 enemy, 0 neutral/)
    expect(screen.getByText(/between −80 and 20/)).toBeInTheDocument()
  })

  test('[FP-150] an unknown profile is a not-found error', async () => {
    renderApp('/world-profiles/nowhere')
    expect(await screen.findByRole('alert')).toHaveTextContent('Not found.')
  })
})

describe('Campaign calendar', () => {
  test('[FP-070] the calendar of a running campaign is replaced with PUT; without game master mode it says why', async () => {
    let put: Schemas['Calendar'] | undefined
    server.use(
      http.put(api('/campaigns/:id/calendar'), () =>
        HttpResponse.json(
          { type: 'about:blank', title: 'Forbidden', status: 403, code: 'game_master_mode_required', request_id: 'req-gm' },
          { status: 403 },
        ),
      ),
    )
    renderApp('/campaigns/valley-days/calendar')
    const name = await screen.findByLabelText('Name of month 2')
    expect(name).toHaveValue('Mud')
    await userEvent.clear(name)
    await userEvent.type(name, 'Rain')
    await userEvent.click(screen.getByRole('button', { name: 'Replace the calendar' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Only in game master mode.')

    server.use(
      http.put(api('/campaigns/:id/calendar'), async ({ request }) => {
        put = (await request.json()) as Schemas['Calendar']
        return HttpResponse.json({ ...calendarView(), calendar: put })
      }),
    )
    await userEvent.click(screen.getByRole('button', { name: 'Replace the calendar' }))
    await waitFor(() => expect(put?.months[1]?.name).toBe('Rain'))
    expect(await screen.findByRole('status')).toHaveTextContent('The calendar is replaced.')
  })
})
