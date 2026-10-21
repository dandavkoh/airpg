import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { delay, http, HttpResponse } from 'msw'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import type { components } from '../../api/schema'
import { themes } from '../../design/theme/registry'
import { installFakeEventSource, latestStream } from '../../test/FakeEventSource'
import { api, campaign, problem, renderApp, server } from '../../test/renderApp'

type Schemas = components['schemas']
type Character = Schemas['CharacterSpec']
// ids from the registry: tests must not know theme names either
const [valleyTheme = '', stationTheme = '', ownTheme = ''] = themes.map((theme) => theme.id)

const stream = () => {
  const source = latestStream()
  return Object.assign(source, {
    progress: (data: Partial<Schemas['ProgressEvent']>) => source.emit('progress', { name: '', chars: 0, ...data }),
  })
}

const calendar = {
  months: [
    { name: 'Thaw', days: 31, season: 0 },
    { name: 'Mud', days: 28, season: 0 },
  ],
  weekdays: ['One'],
  seasons: [{ name: 'Spring', start_month: 0, start_day: 1 }],
} as unknown as Schemas['Calendar']

// ponytail: a world profile has ~40 prompt fields; the form reads only these
const entry = (id: string, overrides: Partial<Schemas['WorldProfile']> = {}, builtin = true): Schemas['WorldProfileEntry'] =>
  ({
    builtin,
    calendar,
    start_time: { day_index: 31, minute: 480 },
    character: { name: 'Ash', description: '', class_name: 'Ranger', race: 'Human', gender: '', attributes: {}, skills: {} },
    profile: {
      id,
      name: id === 'valley' ? 'Frontier Valley' : 'Salvage Station',
      language: 'en',
      description: 'A remote valley.',
      ui_theme: id === 'valley' ? valleyTheme : stationTheme,
      available_classes: ['Ranger', 'Smith'],
      available_races: ['Human'],
      default_player_name: 'Ash',
      default_player_description: '',
      ...overrides,
    },
  }) as unknown as Schemas['WorldProfileEntry']

const check = (character: Character): Schemas['CharacterCheck'] => {
  const dexterity = character.attributes.dexterity ?? 10
  const survival = character.skills.survival ?? 1
  return {
    level: 1,
    min_attribute: 1,
    min_skill: 0,
    points: {
      attribute_total: 4,
      attribute_remaining: 4 - (dexterity - 10),
      skill_total: 5,
      skill_remaining: 5 - (survival - 1),
      max_attribute: 1e100,
      max_skill: 1e100,
    },
    attributes: [
      { id: 'strength', label: 'Strength', abbreviation: 'STR', description: '', value: 10, default: 10 },
      { id: 'dexterity', label: 'Dexterity', abbreviation: 'DEX', description: '', value: dexterity, default: 10 },
    ],
    skills: [{ id: 'survival', label: 'Survival', description: '', value: survival }],
  }
}

let created: Schemas['NewCampaign'][] = []
let checked: Character[] = []

beforeEach(() => {
  created = []
  checked = []
  installFakeEventSource()
  server.use(
    http.get(api('/world-profiles'), () =>
      HttpResponse.json({ profiles: [entry('valley'), entry('station')] }),
    ),
    http.post(api('/world-profiles/:id/character-check'), async ({ request }) => {
      const character = (await request.json()) as Character
      checked.push(character)
      if ((character.attributes.dexterity ?? 10) > 14)
        return HttpResponse.json(
          {
            type: 'about:blank',
            title: 'Invalid action',
            status: 422,
            code: 'invalid_action',
            errors: [{ loc: ['body', 'attributes', 'dexterity'], msg: '5 attribute points needed', type: 'not_enough_points' }],
            request_id: 'req-pts',
          },
          { status: 422 },
        )
      return HttpResponse.json(check(character))
    }),
  )
})
afterEach(() => vi.unstubAllGlobals())

const next = () => userEvent.click(screen.getByRole('button', { name: 'Next' }))

/** World → character → points → summary with the defaults plus a campaign name. */
async function toSummary(name = 'Valley Days') {
  await userEvent.type(await screen.findByLabelText('Campaign name'), name)
  await next()
  await screen.findByRole('heading', { name: 'Character' })
  await next()
  await screen.findByRole('button', { name: 'Raise Dexterity' })
  await next()
  await screen.findByRole('heading', { name: 'Summary' })
}

function serveStart(respond: () => Promise<Response> | Response) {
  server.use(
    http.post(api('/campaigns'), async ({ request }) => {
      created.push((await request.json()) as Schemas['NewCampaign'])
      return respond()
    }),
  )
}

describe('NewGamePage', () => {
  test('[FP-149] the campaign list leads to the new game, also from the empty state', async () => {
    const { router } = renderApp('/')
    await userEvent.click(await screen.findByRole('link', { name: 'Start your first adventure' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'New game' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/new')
  })

  test('[FP-149] a failed profile list shows its error with the request id', async () => {
    server.use(http.get(api('/world-profiles'), () => problem(500, 'internal_error', 'req-wp')))
    renderApp('/new')
    expect(await screen.findByRole('alert')).toHaveTextContent('Request ID: req-wp')
  })

  test('[FP-149] all steps, then the generation with its named phases and the adventure', async () => {
    // the generation answers only once the test has seen its progress, however slow the machine
    let finish = () => {}
    const finished = new Promise<void>((resolve) => (finish = resolve))
    serveStart(async () => {
      await finished
      return HttpResponse.json({ campaign: campaign(), intro: 'Morning mist lies on the green.' }, { status: 201 })
    })
    const { router } = renderApp('/new')
    await toSummary()
    expect(screen.getByText('Frontier Valley', { selector: 'dd' })).toHaveTextContent('Frontier Valley (Starts on 1 Mud, 8:00 AM)')

    await userEvent.click(screen.getByRole('button', { name: 'Start adventure' }))
    expect(await screen.findByRole('heading', { name: 'Your world is being created' })).toHaveFocus()
    const source = stream()
    expect(source.url).toMatch(/^\/api\/v1\/progress\/[0-9a-f-]{36}\/events$/)
    source.progress({ step: 'region', name: 'Green Vale' })
    source.progress({ step: 'receiving', chars: 120 })
    const phases = await screen.findByRole('list', { name: 'Progress' })
    expect(phases).toHaveTextContent('Region: Green Vale')
    expect(screen.getByText('Receiving the answer: 120 characters')).toHaveAttribute('role', 'status')
    finish()

    // FP-027: the adventure opens with the intro as the first entry of its story
    await waitFor(() => expect(router.state.location.pathname).toBe('/campaigns/valley-days'))
    expect(await screen.findByRole('heading', { level: 1, name: 'Valley Days' })).toBeInTheDocument()
    expect(created).toEqual([
      { name: 'Valley Days', world_profile_id: 'valley', language: 'en', character: entry('valley').character },
    ])
    expect(source.closed).toBe(true)
  })

  test('[FP-047] name and description come from the profile, class and origin are its dropdowns, no points are spent', async () => {
    const base = entry('valley', { default_player_name: 'Wren', default_player_description: 'A wanderer.' })
    const template = { name: 'Old template', description: 'Old', class_name: 'Ranger', race: 'Human', gender: '', attributes: { dexterity: 12 }, skills: { survival: 2 } }
    const valley = { ...base, character: template }
    server.use(http.get(api('/world-profiles'), () => HttpResponse.json({ profiles: [valley] })))
    renderApp('/new')
    await userEvent.type(await screen.findByLabelText('Campaign name'), 'X')
    await next()
    expect(await screen.findByLabelText('Character name')).toHaveValue('Wren')
    expect(screen.getByLabelText('Description')).toHaveValue('A wanderer.')
    const classes = screen.getByRole('combobox', { name: 'Class' })
    expect(classes).toHaveValue('Ranger')
    expect(within(classes).getAllByRole('option').map((option) => option.textContent)).toEqual(['— not set —', 'Ranger', 'Smith'])
    await userEvent.selectOptions(classes, 'Smith')
    expect(screen.getByRole('combobox', { name: 'Origin' })).toHaveValue('Human')
    await next()
    expect(await screen.findByRole('meter', { name: 'Attribute points' })).toHaveAttribute('aria-valuetext', '4 of 4 left')
    expect(checked.at(-1)).toMatchObject({ name: 'Wren', class_name: 'Smith', attributes: {}, skills: {} })
  })

  test('[FP-047] a template class or origin the profile no longer lists is not preselected', async () => {
    const own = entry('valley', { available_classes: ['Smith'], available_races: ['Elf', 'Dwarf'] })
    server.use(http.get(api('/world-profiles'), () => HttpResponse.json({ profiles: [own] })))
    renderApp('/new')
    await userEvent.type(await screen.findByLabelText('Campaign name'), 'X')
    await next()
    expect(await screen.findByRole('combobox', { name: 'Origin' })).toHaveValue('')
    expect(screen.getByRole('combobox', { name: 'Class' })).toHaveValue('')
    expect(within(screen.getByRole('combobox', { name: 'Origin' })).getAllByRole('option').map((o) => o.textContent)).toEqual([
      '— not set —',
      'Elf',
      'Dwarf',
    ])
  })

  test('[FP-047] points come from the backend; a refused change shows its error at the row', async () => {
    renderApp('/new')
    await userEvent.type(await screen.findByLabelText('Campaign name'), 'X')
    await next()
    await next()
    const raise = await screen.findByRole('button', { name: 'Raise Dexterity' })
    expect(screen.getByRole('meter', { name: 'Attribute points' })).toHaveAttribute('aria-valuetext', '4 of 4 left')
    for (let i = 0; i < 4; i += 1) {
      await userEvent.click(raise)
      await waitFor(() => expect(raise).not.toHaveAttribute('aria-disabled', 'true'))
    }
    expect(screen.getByRole('meter', { name: 'Attribute points' })).toHaveAttribute('aria-valuetext', '0 of 4 left')
    await userEvent.click(raise) // dexterity 15: the backend refuses
    expect(await screen.findByText('Not enough points left.')).toBeInTheDocument()
    expect(raise).toHaveAccessibleDescription('Not enough points left.')
    expect(raise).toHaveFocus()
    expect(checked.at(-1)?.attributes).toEqual({ dexterity: 15 })
    expect(screen.getByRole('meter', { name: 'Attribute points' })).toHaveAttribute('aria-valuetext', '0 of 4 left')
  })

  test('[FP-047] a 422 of the start puts each field error back at its step', async () => {
    serveStart(() =>
      HttpResponse.json(
        {
          type: 'about:blank',
          title: 'Validation failed',
          status: 422,
          code: 'validation_error',
          errors: [{ loc: ['body', 'language'], msg: "String should match pattern '…'", type: 'string_pattern_mismatch' }],
          request_id: 'req-422',
        },
        { status: 422 },
      ),
    )
    renderApp('/new')
    await toSummary()
    await userEvent.click(screen.getByRole('button', { name: 'Start adventure' }))
    const language = await screen.findByLabelText('Narration language')
    expect(screen.getByRole('heading', { name: 'World' })).toHaveFocus()
    expect(language).toHaveAccessibleDescription(expect.stringContaining('This format is not valid.'))
    expect(language).toHaveAttribute('aria-invalid', 'true')
  })

  test('[FP-047] a character the backend refuses stays on the character step with the field error', async () => {
    server.use(
      http.post(api('/world-profiles/:id/character-check'), () =>
        HttpResponse.json(
          {
            type: 'about:blank',
            title: 'Validation failed',
            status: 422,
            code: 'validation_error',
            errors: [{ loc: ['body', 'name'], msg: 'String should have at least 1 character', type: 'string_too_short' }],
            request_id: 'req-name',
          },
          { status: 422 },
        ),
      ),
    )
    renderApp('/new')
    await userEvent.type(await screen.findByLabelText('Campaign name'), 'X')
    await next()
    await userEvent.clear(await screen.findByLabelText('Character name'))
    await next()
    expect(await screen.findByText('Please fill this in.')).toBeInTheDocument()
    expect(screen.getByLabelText('Character name')).toHaveAttribute('aria-invalid', 'true')
    expect(screen.getByRole('heading', { name: 'Character' })).toBeInTheDocument()
  })

  test('[TI-14] cancelling aborts the request and returns to the summary with the choices kept', async () => {
    let aborted = false
    server.use(
      http.post(api('/campaigns'), async ({ request }) => {
        request.signal.addEventListener('abort', () => {
          aborted = true
        })
        await delay('infinite')
        return HttpResponse.json({})
      }),
    )
    renderApp('/new')
    await toSummary('Kept Name')
    await userEvent.click(screen.getByRole('button', { name: 'Start adventure' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Cancel' }))
    expect(await screen.findByText(/The generation was cancelled/)).toBeInTheDocument()
    expect(screen.getByText('Kept Name')).toBeInTheDocument()
    expect(stream().closed).toBe(true)
    await waitFor(() => expect(aborted).toBe(true))
  })

  test('[FP-149] an AI outage keeps the summary and says so', async () => {
    serveStart(() => problem(503, 'ai_unavailable', 'req-ai'))
    renderApp('/new')
    await toSummary()
    await userEvent.click(screen.getByRole('button', { name: 'Start adventure' }))
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('The AI cannot be reached right now. Your input is kept.')
    expect(alert).toHaveTextContent('Request ID: req-ai')
    expect(screen.getByRole('heading', { name: 'Summary' })).toBeInTheDocument()
  })

  test('[NF-12] the narration language defaults to the UI language and takes any code', async () => {
    serveStart(() => HttpResponse.json({ campaign: campaign(), intro: 'Olá.' }, { status: 201 }))
    renderApp('/new')
    const language = await screen.findByLabelText('Narration language')
    expect(language).toHaveValue('en')
    await userEvent.clear(language)
    await userEvent.type(language, 'pt-BR')
    expect(language).toHaveAccessibleDescription(expect.stringContaining('Brazilian Portuguese'))
    await userEvent.type(screen.getByLabelText('Campaign name'), 'Rio')
    await next()
    await next()
    await screen.findByRole('button', { name: 'Raise Dexterity' })
    await next()
    await userEvent.click(await screen.findByRole('button', { name: 'Start adventure' }))
    await waitFor(() => expect(created[0]?.language).toBe('pt-BR'))
  })

  test('[NF-15] the preview shows the chosen world profile’s theme without switching the page', async () => {
    renderApp('/new')
    const preview = await screen.findByTestId('theme-preview')
    expect(preview).toHaveAttribute('data-theme', valleyTheme)
    const pageTheme = document.documentElement.dataset.theme
    await userEvent.click(screen.getByRole('radio', { name: /Salvage Station/ }))
    expect(preview).toHaveAttribute('data-theme', stationTheme)
    expect(document.documentElement.dataset.theme).toBe(pageTheme)
  })

  test('[NF-15] an unknown theme id falls back silently to the app default', async () => {
    server.use(
      http.get(api('/world-profiles'), () => HttpResponse.json({ profiles: [entry('valley', { ui_theme: 'gone-theme' })] })),
    )
    renderApp('/new')
    expect(await screen.findByTestId('theme-preview')).toHaveAttribute('data-theme', document.documentElement.dataset.theme)
  })

  test('[FP-048] saving as world profile keeps theme, start date and character, and selects it', async () => {
    let saved: Schemas['StartProfile'] | undefined
    server.use(
      http.post(api('/world-profiles'), async ({ request }) => {
        saved = (await request.json()) as Schemas['StartProfile']
        const own = { ...saved, builtin: false }
        server.use(
          http.get(api('/world-profiles'), () =>
            HttpResponse.json({ profiles: [entry('valley'), entry('station'), own] }),
          ),
        )
        return HttpResponse.json(own, { status: 201 })
      }),
    )
    renderApp('/new')
    await toSummary()
    await userEvent.click(screen.getByRole('button', { name: 'Save as world profile' }))
    const dialog = screen.getByRole('dialog', { name: 'Save as world profile' })
    await userEvent.type(within(dialog).getByLabelText('Profile name'), 'Grüne Täler')
    await userEvent.selectOptions(within(dialog).getByLabelText('Theme'), ownTheme)
    expect(within(dialog).getByTestId('theme-preview')).toHaveAttribute('data-theme', ownTheme)
    await userEvent.selectOptions(within(dialog).getByLabelText('Month'), 'Mud')
    expect(within(within(dialog).getByLabelText('Day')).getAllByRole('option')).toHaveLength(28)
    await userEvent.selectOptions(within(dialog).getByLabelText('Day'), '2')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Save profile' }))

    expect(await screen.findByText('“Grüne Täler” saved as world profile.')).toBeInTheDocument()
    expect(saved?.profile).toMatchObject({ id: 'grune-taler', name: 'Grüne Täler', ui_theme: ownTheme, language: 'en' })
    expect(saved?.start_time).toEqual({ day_index: 32, minute: 480 })
    expect(saved?.character?.name).toBe('Ash')
    // the summary now names the own profile
    expect(await screen.findByText('Grüne Täler', { selector: 'dd', exact: false })).toBeInTheDocument()
  })

  test('[FP-048] a taken profile name is shown in the dialog with its request id', async () => {
    server.use(http.post(api('/world-profiles'), () => problem(409, 'conflict', 'req-taken')))
    renderApp('/new')
    await toSummary()
    await userEvent.click(screen.getByRole('button', { name: 'Save as world profile' }))
    const dialog = screen.getByRole('dialog')
    await userEvent.type(within(dialog).getByLabelText('Profile name'), 'Frontier Valley')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Save profile' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Request ID: req-taken')
  })
})
