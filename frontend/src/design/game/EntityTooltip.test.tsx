import { act, screen } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, test } from 'vitest'
import { api, renderApp, server } from '../../test/renderApp'

// the tooltip opens after its delay and then loads: more than the default wait under a full, parallel run
const OPEN_WAIT = { timeout: 4000 }

describe('Entity tooltips', () => {
  test('[FP-157] focusing a character or a way shows who or what it is, loaded when it opens', async () => {
    server.use(
      http.get(api('/campaigns/:id/actors/:aid'), () =>
        HttpResponse.json({ id: 'hedda-brook', name: 'Hedda Brook', level: 3, race: 'Human', class_name: 'Farmer', short_description: 'Keeps sheep by the river.', health: 10, attributes: {} }),
      ),
      http.get(api('/campaigns/:id/locations/:lid'), () =>
        HttpResponse.json({ id: 'old-mill', name: 'Old Mill', description: 'A creaking wheel.', short_description: '', region_id: 'millbrook' }),
      ),
    )
    renderApp('/campaigns/valley-days')
    const hedda = await screen.findByRole('link', { name: 'Character sheet of Hedda Brook' })
    act(() => hedda.focus())
    expect((await screen.findAllByText('Keeps sheep by the river.', {}, OPEN_WAIT)).length).toBeGreaterThan(0)
    expect(screen.getAllByText('Level 3 · Human · Farmer').length).toBeGreaterThan(0)
    act(() => screen.getByRole('button', { name: /To Old Mill/ }).focus())
    expect((await screen.findAllByText('A creaking wheel.', {}, OPEN_WAIT)).length).toBeGreaterThan(0)
  })
})
