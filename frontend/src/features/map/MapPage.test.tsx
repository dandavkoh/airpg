import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { beforeEach, describe, expect, test } from 'vitest'
import type { components } from '../../api/schema'
import { api, problem, renderApp, scene, server } from '../../test/renderApp'

type Schemas = components['schemas']
const PATH = '/campaigns/valley-days/map'

const node = (id: string, name: string, flags: Partial<Schemas['MapNode']> = {}): Schemas['MapNode'] => ({
  id,
  name,
  region_id: 'millbrook',
  visited: true,
  favorite: false,
  stub: false,
  here: false,
  ...flags,
})

let favorite = false
let calls: { method: string; url: string; body: unknown }[] = []

const regionMap = (regionId: string): Schemas['RegionMap'] =>
  regionId === 'whispering-wood'
    ? { region_id: 'whispering-wood', nodes: [node('glade', 'Quiet Glade', { region_id: 'whispering-wood' })], edges: [] }
    : {
        region_id: 'millbrook',
        nodes: [
          node('village-green', 'Village Green', { here: true }),
          node('old-mill', 'Old Mill', { favorite }),
          node('river-dock', 'River Dock', { visited: false, stub: true }),
        ],
        edges: [
          { exit_id: 'to-mill', from_id: 'village-green', to_id: 'old-mill', travel_minutes: 5, leaves_region: false },
          { exit_id: 'to-green', from_id: 'old-mill', to_id: 'village-green', travel_minutes: 5, leaves_region: false },
          { exit_id: 'to-dock', from_id: 'village-green', to_id: 'river-dock', travel_minutes: 4, leaves_region: false },
        ],
      }

beforeEach(() => {
  favorite = false
  calls = []
  server.use(
    http.get(api('/campaigns/:id/map/region'), ({ request }) =>
      HttpResponse.json(regionMap(new URL(request.url).searchParams.get('region_id') ?? 'millbrook')),
    ),
    http.get(api('/campaigns/:id/map/world'), () =>
      HttpResponse.json({
        regions: [
          { id: 'millbrook', name: 'Millbrook Hamlet', parent_region_id: null, visited: true, here: true, pending: false },
          { id: 'whispering-wood', name: 'Whispering Wood', parent_region_id: null, visited: true, here: false, pending: false },
          { id: 'far-hills', name: 'Far Hills', parent_region_id: null, visited: false, here: false, pending: true },
        ],
        links: [{ from_id: 'millbrook', to_id: 'whispering-wood' }],
      } satisfies Schemas['WorldMap']),
    ),
    http.get(api('/campaigns/:id/fast-travel/preview'), ({ request }) => {
      const destination = new URL(request.url).searchParams.get('destination_id')
      return HttpResponse.json({
        origin_id: 'village-green',
        destination_id: destination,
        travel_minutes: 5,
        steps: [{ exit_id: 'to-mill', from_location_id: 'village-green', to_location_id: 'old-mill', travel_minutes: 5 }],
      })
    }),
    http.post(api('/campaigns/:id/fast-travel'), async ({ request }) => {
      calls.push({ method: 'POST', url: new URL(request.url).pathname, body: await request.json() })
      return HttpResponse.json(scene())
    }),
    http.put(api('/campaigns/:id/locations/:lid/favorite'), async ({ request, params }) => {
      const body = (await request.json()) as { favorite: boolean }
      calls.push({ method: 'PUT', url: new URL(request.url).pathname, body })
      favorite = body.favorite
      return HttpResponse.json({ id: params.lid, name: 'Old Mill', favorite })
    }),
  )
})

const regionList = () => screen.findByRole('list', { name: 'Places in Millbrook Hamlet' })

describe('Map', () => {
  test('[FP-146] the list gives the same as the graph: places with their state and their ways', async () => {
    renderApp(PATH)
    const list = await regionList()
    const green = within(list).getByRole('listitem', { name: /^Village Green/ })
    expect(green).toHaveTextContent('You are here')
    expect(green).toHaveTextContent('To Old Mill, 5 min')
    expect(green).toHaveTextContent('To River Dock, 4 min')
    expect(within(list).getByRole('listitem', { name: /^River Dock/ })).toHaveTextContent('Unexplored')
    expect(screen.getByTestId('graph')).toHaveAttribute('aria-hidden', 'true')
  })

  test('[FP-065] [FP-146] fast travel shows the route and time first, then travels and returns to the adventure', async () => {
    const { router } = renderApp(PATH)
    const list = await regionList()
    expect(within(list).queryByRole('button', { name: 'Travel to River Dock' })).not.toBeInTheDocument()
    expect(within(list).queryByRole('button', { name: 'Travel to Village Green' })).not.toBeInTheDocument()
    await userEvent.click(within(list).getByRole('button', { name: 'Travel to Old Mill' }))
    const dialog = await screen.findByRole('dialog', { name: 'Travel to Old Mill?' })
    expect(dialog).toHaveTextContent('5 minutes')
    expect(within(dialog).getByRole('list', { name: 'Route' })).toHaveTextContent('Village Green → Old Mill')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Travel' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/campaigns/valley-days'))
    expect(calls).toEqual([{ method: 'POST', url: '/api/v1/campaigns/valley-days/fast-travel', body: { destination_id: 'old-mill', companion_ids: [] } }])
  })

  test('[FP-065] a refused route says why', async () => {
    server.use(
      http.get(api('/campaigns/:id/fast-travel/preview'), () =>
        HttpResponse.json(
          { type: 'about:blank', title: 'Invalid action', status: 422, code: 'invalid_action', detail: 'no_route: no known route', request_id: 'req-ft' },
          { status: 422 },
        ),
      ),
    )
    renderApp(PATH)
    await userEvent.click(within(await regionList()).getByRole('button', { name: 'Travel to Old Mill' }))
    const dialog = await screen.findByRole('dialog', { name: 'Travel to Old Mill?' })
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('There is no known way there.')
    expect(within(dialog).queryByRole('button', { name: 'Travel' })).not.toBeInTheDocument()
  })

  test('[FP-148] [FP-067] a place is marked as favorite and listed under favorites', async () => {
    renderApp(PATH)
    await userEvent.click(within(await regionList()).getByRole('button', { name: 'Mark Old Mill as favorite' }))
    await waitFor(() => expect(calls).toEqual([{ method: 'PUT', url: '/api/v1/campaigns/valley-days/locations/old-mill/favorite', body: { favorite: true } }]))
    await userEvent.click(screen.getByRole('tab', { name: 'Favorites' }))
    const favorites = await screen.findByRole('list', { name: 'Favorite places' })
    expect(within(favorites).getByRole('listitem', { name: /^Old Mill/ })).toHaveTextContent('Millbrook Hamlet')
    expect(within(favorites).getByRole('button', { name: 'Travel to Old Mill' })).toBeInTheDocument()
  })

  test('[FP-148] without favorites the tab says how to add one', async () => {
    renderApp(PATH)
    await userEvent.click(await screen.findByRole('tab', { name: 'Favorites' }))
    expect(await screen.findByText('No favorite places yet.')).toBeInTheDocument()
  })

  test('[FP-146] the world map lists regions; a region opens its map', async () => {
    renderApp(PATH)
    await userEvent.click(await screen.findByRole('tab', { name: 'World' }))
    const regions = await screen.findByRole('list', { name: 'Regions' })
    expect(within(regions).getByRole('listitem', { name: /^Millbrook Hamlet/ })).toHaveTextContent('You are here')
    expect(within(regions).getByRole('listitem', { name: /^Far Hills/ })).toHaveTextContent('Not explored yet')
    expect(within(regions).getByRole('listitem', { name: /^Millbrook Hamlet/ })).toHaveTextContent('Leads to Whispering Wood')
    await userEvent.click(within(regions).getByRole('button', { name: 'Show map of Whispering Wood' }))
    expect(await screen.findByRole('list', { name: 'Places in Whispering Wood' })).toHaveTextContent('Quiet Glade')
  })

  test('[FP-146] a failed map shows its request id', async () => {
    server.use(http.get(api('/campaigns/:id/map/region'), () => problem(500, 'internal_error', 'req-map')))
    renderApp(PATH)
    expect(await screen.findByText('Request ID: req-map')).toBeInTheDocument()
  })
})

describe('Map editing', () => {
  const gameMaster = (on: boolean) =>
    server.use(http.get(api('/campaigns/:id/rules'), () => HttpResponse.json({ game_master_mode: on })))
  const record = () =>
    server.use(
      http.post(api('/campaigns/:id/exits'), async ({ request }) => {
        calls.push({ method: 'POST', url: new URL(request.url).pathname, body: await request.json() })
        return HttpResponse.json([], { status: 201 })
      }),
      http.delete(api('/campaigns/:id/exits/:eid'), ({ request }) => {
        calls.push({ method: 'DELETE', url: new URL(request.url).pathname, body: null })
        return new HttpResponse(null, { status: 204 })
      }),
      http.delete(api('/campaigns/:id/locations/:lid'), ({ request }) => {
        calls.push({ method: 'DELETE', url: new URL(request.url).pathname, body: null })
        return new HttpResponse(null, { status: 204 })
      }),
    )

  test('[FP-063] a way to a new room is added; it is generated when first entered', async () => {
    gameMaster(false)
    record()
    renderApp(PATH)
    const green = within(await regionList()).getByRole('listitem', { name: /^Village Green/ })
    await userEvent.click(within(green).getByRole('button', { name: 'Add a way from Village Green' }))
    const dialog = await screen.findByRole('dialog', { name: 'A new way from Village Green' })
    await userEvent.click(within(dialog).getByRole('radio', { name: 'A new place here (a room, a square …)' }))
    await userEvent.type(within(dialog).getByRole('textbox', { name: 'Name' }), 'Bakery')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Add a way' }))
    await waitFor(() =>
      expect(calls).toEqual([
        {
          method: 'POST',
          url: '/api/v1/campaigns/valley-days/exits',
          body: { from_location_id: 'village-green', travel_minutes: 5, bidirectional: true, new_place: { name: 'Bakery', description: '', kind: 'location' } },
        },
      ]),
    )
    expect(await screen.findByText('New way from Village Green added.')).toBeInTheDocument()
  })

  test('[FP-061] [FP-063] a region within this one and a way to a known place; refusals say why', async () => {
    gameMaster(false)
    record()
    server.use(
      http.post(api('/campaigns/:id/exits'), () =>
        HttpResponse.json(
          { type: 'about:blank', title: 'Invalid action', status: 422, code: 'invalid_action', detail: 'duplicate_exit: exists', request_id: 'req-x' },
          { status: 422 },
        ),
      ),
    )
    renderApp(PATH)
    const mill = within(await regionList()).getByRole('listitem', { name: /^Old Mill/ })
    await userEvent.click(within(mill).getByRole('button', { name: 'Add a way from Old Mill' }))
    const dialog = await screen.findByRole('dialog', { name: 'A new way from Old Mill' })
    expect(within(dialog).getByRole('combobox', { name: 'Destination' })).toHaveDisplayValue('Village Green')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Add a way' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('There is already a way there.')
  })

  test('[FP-063] a way is removed by its own button', async () => {
    gameMaster(false)
    record()
    renderApp(PATH)
    await userEvent.click(within(await regionList()).getByRole('button', { name: 'Remove the way from Village Green to River Dock' }))
    await waitFor(() => expect(calls).toEqual([{ method: 'DELETE', url: '/api/v1/campaigns/valley-days/exits/to-dock', body: null }]))
  })

  test('[FP-074] without game master mode places and regions are not edited', async () => {
    gameMaster(false)
    renderApp(PATH)
    await regionList()
    expect(screen.queryByRole('button', { name: 'Edit Old Mill' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Edit region Millbrook Hamlet' })).not.toBeInTheDocument()
  })

  test('[FP-074] the game master deletes a place after confirming; where you are cannot be deleted', async () => {
    gameMaster(true)
    record()
    renderApp(PATH)
    const list = await regionList()
    expect(await within(list).findByRole('button', { name: 'Edit Old Mill' })).toBeInTheDocument()
    expect(within(list).queryByRole('button', { name: 'Delete Village Green' })).not.toBeInTheDocument()
    await userEvent.click(within(list).getByRole('button', { name: 'Delete Old Mill' }))
    const dialog = await screen.findByRole('dialog', { name: 'Delete Old Mill?' })
    await userEvent.click(within(dialog).getByRole('button', { name: 'Delete place' }))
    await waitFor(() => expect(calls).toEqual([{ method: 'DELETE', url: '/api/v1/campaigns/valley-days/locations/old-mill', body: null }]))
  })

  test('[FP-074] a place is edited with its texts prefilled', async () => {
    gameMaster(true)
    server.use(
      http.get(api('/campaigns/:id/locations/:lid'), () =>
        HttpResponse.json({ id: 'old-mill', name: 'Old Mill', short_description: 'A mill.', description: 'Creaky.', region_id: 'millbrook' }),
      ),
      http.put(api('/campaigns/:id/locations/:lid'), async ({ request }) => {
        calls.push({ method: 'PUT', url: new URL(request.url).pathname, body: await request.json() })
        return HttpResponse.json({ id: 'old-mill', name: 'New Mill' })
      }),
    )
    renderApp(PATH)
    await userEvent.click(await within(await regionList()).findByRole('button', { name: 'Edit Old Mill' }))
    const dialog = await screen.findByRole('dialog', { name: 'Edit Old Mill' })
    const name = await within(dialog).findByRole('textbox', { name: 'Name' })
    expect(within(dialog).getByRole('textbox', { name: 'Description' })).toHaveValue('Creaky.')
    await userEvent.clear(name)
    await userEvent.type(name, 'New Mill')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Save' }))
    await waitFor(() =>
      expect(calls).toEqual([
        { method: 'PUT', url: '/api/v1/campaigns/valley-days/locations/old-mill', body: { name: 'New Mill', short_description: 'A mill.', description: 'Creaky.' } },
      ]),
    )
  })

  test('[FP-061] regions nest: the world list shows what lies within, a region shows its path and the regions in it', async () => {
    gameMaster(false)
    server.use(
      http.get(api('/campaigns/:id/map/world'), () =>
        HttpResponse.json({
          regions: [
            { id: 'millbrook', name: 'Millbrook Hamlet', parent_region_id: 'vale', visited: true, here: true, pending: false },
            { id: 'vale', name: 'The Vale', parent_region_id: null, visited: true, here: false, pending: false },
            { id: 'golden-inn', name: 'Golden Inn', parent_region_id: 'millbrook', visited: false, here: false, pending: true },
          ],
          links: [],
        } satisfies Schemas['WorldMap']),
      ),
    )
    renderApp(PATH)
    await regionList()
    expect(await screen.findByRole('navigation', { name: 'Lies within' })).toHaveTextContent('The Vale')
    expect(screen.getByRole('region', { name: 'Within Millbrook Hamlet' })).toHaveTextContent('Golden Inn')
    await userEvent.click(screen.getByRole('tab', { name: 'World' }))
    const regions = await screen.findByRole('list', { name: 'Regions' })
    const vale = within(regions).getByRole('listitem', { name: /^The Vale/ })
    const inVale = within(vale).getByRole('list', { name: 'Within The Vale' })
    const hamlet = within(inVale).getByRole('listitem', { name: /^Millbrook Hamlet/ })
    expect(within(hamlet).getByRole('list', { name: 'Within Millbrook Hamlet' })).toHaveTextContent('Golden Inn')
  })
})
