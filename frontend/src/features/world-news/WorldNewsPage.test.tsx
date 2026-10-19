import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, test } from 'vitest'
import type { components } from '../../api/schema'
import { api, historyEntry, problem, renderApp, server } from '../../test/renderApp'

type Schemas = components['schemas']
const PATH = '/campaigns/valley-days/news'

const away = JSON.stringify({ minutes: 180, left: ['hedda-brook'], arrived: ['old-tam'], entry_ids: ['h-off'] })

const news = (): Schemas['WorldNews'] => ({
  items: [
    { heard: false, entry: historyEntry({ id: 'h-away', role: 'system', kind: 'while-away', content: away, location_id: 'village-green', time: { day_index: 31, minute: 700 } }) },
    { heard: true, entry: historyEntry({ id: 'h-off', role: 'system', kind: 'offscreen', content: 'Hedda sold her lamb at the market.', location_id: 'old-mill', time: { day_index: 31, minute: 650 } }) },
    { heard: false, entry: historyEntry({ id: 'h-arr', role: 'system', kind: 'npc-arrived', content: 'Old Tam ← River Dock', location_id: 'village-green', time: { day_index: 31, minute: 600 } }) },
  ],
  whereabouts: [
    { actor_id: 'hedda-brook', name: 'Hedda Brook', location_id: 'old-mill', location_name: 'Old Mill', time: { day_index: 31, minute: 650 }, here: false },
    { actor_id: 'old-tam', name: 'Old Tam', location_id: 'village-green', location_name: 'Village Green', time: { day_index: 31, minute: 700 }, here: true },
  ],
  names: { 'hedda-brook': 'Hedda Brook', 'old-tam': 'Old Tam', 'village-green': 'Village Green', 'old-mill': 'Old Mill' },
})

describe('World news', () => {
  test('[NF-14] [FP-028] news newest first: what you saw, what you were told on your return, and the report itself', async () => {
    server.use(http.get(api('/campaigns/:id/world-news'), () => HttpResponse.json(news())))
    renderApp(PATH)
    const list = await screen.findByRole('list', { name: 'News' })
    const items = within(list).getAllByRole('listitem')
    expect(items).toHaveLength(3)
    expect(items[0]).toHaveTextContent('Back at Village Green after 180 minutes: Hedda Brook left, Old Tam came.')
    expect(items[0]).toHaveTextContent('Mud 1, 11:40 AM')
    expect(items[1]).toHaveTextContent('Heard on your return')
    expect(items[1]).toHaveTextContent('Hedda sold her lamb at the market.')
    expect(items[1]).toHaveTextContent('Old Mill')
    expect(items[2]).toHaveTextContent('Seen')
    expect(items[2]).toHaveTextContent('Old Tam ← River Dock')
  })

  test('[NF-14] known whereabouts are the last sightings, with a way to the character', async () => {
    server.use(http.get(api('/campaigns/:id/world-news'), () => HttpResponse.json(news())))
    renderApp(PATH)
    const list = await screen.findByRole('list', { name: 'Last seen' })
    const hedda = within(list).getByRole('listitem', { name: /^Hedda Brook/ })
    expect(hedda).toHaveTextContent('Last seen at Old Mill, Mud 1, 10:50 AM')
    expect(within(list).getByRole('listitem', { name: /^Old Tam/ })).toHaveTextContent('Here now')
    expect(within(hedda).getByRole('link', { name: 'Character sheet of Hedda Brook' })).toHaveAttribute('href', '/campaigns/valley-days/characters/hedda-brook')
  })

  test('[NF-14] nothing heard yet, and a failed load', async () => {
    server.use(http.get(api('/campaigns/:id/world-news'), () => HttpResponse.json({ items: [], whereabouts: [], names: {} })))
    renderApp(PATH)
    expect(await screen.findByText('No news yet.')).toBeInTheDocument()
    expect(screen.getByText('You have not seen anyone yet.')).toBeInTheDocument()
    server.use(http.get(api('/campaigns/:id/world-news'), () => problem(500, 'internal_error', 'req-news')))
    renderApp(PATH)
    expect(await screen.findByText('Request ID: req-news')).toBeInTheDocument()
  })

  test('[FP-028] a while-away report in the story reads as text, not data', async () => {
    server.use(
      http.get(api('/campaigns/:id/world-news'), () => HttpResponse.json(news())),
      http.get(api('/campaigns/:id/history'), () =>
        HttpResponse.json([historyEntry(), historyEntry({ id: 'h-away', role: 'system', kind: 'while-away', content: away, location_id: 'village-green' })]),
      ),
    )
    renderApp('/campaigns/valley-days')
    const story = await screen.findByRole('region', { name: 'Story so far' })
    expect(await within(story).findByText('Back at Village Green after 180 minutes: Hedda Brook left, Old Tam came.')).toBeInTheDocument()
    expect(story).not.toHaveTextContent('entry_ids')
  })
})
