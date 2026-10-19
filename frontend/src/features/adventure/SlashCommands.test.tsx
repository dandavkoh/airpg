import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { describe, expect, test } from 'vitest'
import { api, problem, renderApp, scene, server } from '../../test/renderApp'

const PATH = '/campaigns/valley-days'
const gameMaster = (on: boolean) => server.use(http.get(api('/campaigns/:id/rules'), () => HttpResponse.json({ game_master_mode: on })))
const field = () => screen.findByRole('textbox', { name: 'Your action' })

describe('Slash commands', () => {
  test('[FP-160] typing a slash offers the commands; arrows choose, Tab completes; nothing becomes a turn', async () => {
    gameMaster(false)
    let turns = 0
    server.use(http.post(api('/campaigns/:id/turns'), () => {
      turns += 1
      return HttpResponse.json({}, { status: 202 })
    }))
    const user = userEvent.setup()
    renderApp(PATH)
    await user.type(await field(), '/')
    const list = screen.getByRole('listbox', { name: 'Commands' })
    expect(within(list).queryByRole('option', { name: /\/kill/ })).not.toBeInTheDocument() // game master only
    await user.keyboard('{ArrowDown}')
    expect(within(list).getAllByRole('option')[1]).toHaveAttribute('aria-selected', 'true')
    await user.type(await field(), 'we')
    expect(within(list).getByRole('option', { name: /\/weather/ })).toHaveAttribute('aria-selected', 'true')
    await user.keyboard('{Tab}')
    expect(await field()).toHaveValue('/weather ')
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument()
    await user.keyboard('{Enter}')
    const result = await screen.findByRole('status', { name: 'Result of /weather' })
    expect(result).toHaveTextContent('No weather here.') // from the scene, no AI call
    expect(turns).toBe(0)
  })

  test('[FP-160] /help lists the commands; an unknown one says so; game master commands are refused without the mode', async () => {
    gameMaster(false)
    const user = userEvent.setup()
    renderApp(PATH)
    await user.type(await field(), '/help{Enter}')
    const help = await screen.findByRole('status', { name: 'Result of /help' })
    expect(help).toHaveTextContent('/weather — the weather here')
    expect(help).not.toHaveTextContent('/kill')
    await user.type(await field(), '/fly{Enter}')
    expect(await screen.findByRole('alert', { name: 'Result of /fly' })).toHaveTextContent('There is no command /fly. /help lists them.')
    await user.type(await field(), '/kill hedda{Enter}')
    expect(await screen.findByRole('alert', { name: 'Result of /kill hedda' })).toHaveTextContent('/kill needs game master mode.')
  })

  test('[FP-162] in game master mode a cheat goes to the admin endpoint, names resolve to ids, refusals are shown', async () => {
    gameMaster(true)
    server.use(http.get(api('/campaigns/:id/admin/npcs'), () => HttpResponse.json([])))
    const sent: unknown[] = []
    server.use(
      http.post(api('/campaigns/:id/admin/commands'), async ({ request }) => {
        sent.push(await request.json())
        return HttpResponse.json({ scene: scene(), actor: null })
      }),
    )
    const user = userEvent.setup()
    renderApp(PATH)
    await user.type(await field(), '/awardxp 50 "Hedda Brook"{Enter}')
    expect(await screen.findByRole('status', { name: 'Result of /awardxp' })).toHaveTextContent('Done.')
    await user.type(await field(), '/heal{Enter}')
    await screen.findByRole('status', { name: 'Result of /heal' })
    expect(sent).toEqual([
      { type: 'award_xp', amount: 50, actor_id: 'hedda-brook' },
      { type: 'heal', actor_id: null },
    ])
    await user.type(await field(), '/kill Nobody{Enter}')
    expect(await screen.findByRole('alert', { name: 'Result of /kill' })).toHaveTextContent('Nobody called Nobody is known.')
    server.use(http.post(api('/campaigns/:id/admin/commands'), () => problem(422, 'validation_error')))
    await user.type(await field(), '/time 5{Enter}')
    expect(await screen.findByRole('alert', { name: 'Result of /time' })).toBeInTheDocument()
  })

  test('[FP-161] information commands open the view that answers them', async () => {
    gameMaster(false)
    const user = userEvent.setup()
    const { router } = renderApp(PATH)
    await user.type(await field(), '/scheduled{Enter}')
    await screen.findByRole('heading', { name: 'Story tools' })
    expect(router.state.location.pathname + router.state.location.search).toBe('/campaigns/valley-days/story?tab=scheduled')
  })
})
