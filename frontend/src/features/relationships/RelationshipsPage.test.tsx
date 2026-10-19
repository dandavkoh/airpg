import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, test } from 'vitest'
import { api, problem, renderApp, server } from '../../test/renderApp'

const PATH = '/campaigns/valley-days/relationships'

describe('Relationship graph', () => {
  test('[FP-145] the list next to the graph has every relationship in both directions', async () => {
    server.use(
      http.get(api('/campaigns/:id/relationships'), () =>
        HttpResponse.json({
          nodes: [
            { id: 'player', name: 'Ash', image_id: null, is_player: true },
            { id: 'hedda-brook', name: 'Hedda Brook', image_id: null, is_player: false },
          ],
          edges: [
            { source: 'hedda-brook', target: 'player', label: 'grateful for the lamb' },
            { source: 'player', target: 'hedda-brook', label: 'trusts' },
          ],
        }),
      ),
    )
    renderApp(PATH)
    const list = await screen.findByRole('list', { name: 'Characters and their relationships' })
    const hedda = within(list).getByRole('listitem', { name: 'Hedda Brook' })
    expect(within(hedda).getByRole('list', { name: 'Relationships of Hedda Brook' })).toHaveTextContent('→ Ash: grateful for the lamb')
    expect(within(hedda).getByRole('list', { name: 'Others about Hedda Brook' })).toHaveTextContent('← Ash: trusts')
    expect(within(hedda).getByRole('link', { name: 'Character sheet of Hedda Brook' })).toHaveAttribute('href', '/campaigns/valley-days/characters/hedda-brook')
    expect(within(list).getByRole('listitem', { name: 'Ash' })).toHaveTextContent('You')
    expect(screen.getByTestId('graph')).toHaveAttribute('aria-hidden', 'true')
  })

  test('[FP-145] no relationships yet, and a failed load', async () => {
    server.use(http.get(api('/campaigns/:id/relationships'), () => HttpResponse.json({ nodes: [], edges: [] })))
    renderApp(PATH)
    expect(await screen.findByText('No relationships recorded yet')).toBeInTheDocument()
    server.use(http.get(api('/campaigns/:id/relationships'), () => problem(500, 'internal_error', 'req-rel')))
    renderApp(PATH)
    expect(await screen.findByText('Request ID: req-rel')).toBeInTheDocument()
  })
})
