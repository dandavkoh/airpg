import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, test } from 'vitest'
import { api, problem, renderApp, server, sheet } from '../../test/renderApp'

const PATH = '/campaigns/valley-days/stats'

describe('Statistics', () => {
  test('[FP-159] basic information, vitality, point pools, attributes and abilities, all as sent by the backend', async () => {
    renderApp(PATH)
    const points = await screen.findByRole('table', { name: 'Points' })
    expect(within(points).getByRole('row', { name: 'Attribute points 0 free of 2' })).toBeInTheDocument()
    expect(within(points).getByRole('row', { name: 'Skill points 1 free of 3' })).toBeInTheDocument()
    expect(within(screen.getByRole('table', { name: 'Attributes' })).getByRole('row', { name: 'Strength 12 → 15' })).toBeInTheDocument()
    expect(within(screen.getByRole('table', { name: 'Basic information' })).getByRole('row', { name: 'Race and class Human · Ranger' })).toBeInTheDocument()
    expect(within(screen.getByRole('table', { name: 'Health and needs' })).getByRole('row', { name: /^Food 641/ })).toBeInTheDocument()
    expect(within(screen.getByRole('table', { name: 'Abilities' })).getByRole('row', { name: 'Passive 1' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'To the character sheet' })).toHaveAttribute('href', '/campaigns/valley-days/character')
  })

  test('[FP-159] a maximum the rules leave open reads as no limit', async () => {
    const points = { ...sheet().points, max_attribute: 1e308 }
    server.use(http.get(api('/campaigns/:id/player/sheet'), () => HttpResponse.json(sheet({ points }))))
    renderApp(PATH)
    expect(await screen.findByRole('row', { name: 'Highest attribute no limit' })).toBeInTheDocument()
    expect(screen.getByRole('row', { name: 'Highest skill 20' })).toBeInTheDocument()
  })

  test('[FP-159] a failed load shows its request id', async () => {
    server.use(http.get(api('/campaigns/:id/player/sheet'), () => problem(500, 'internal_error', 'req-stats')))
    renderApp(PATH)
    expect(await screen.findByText('Request ID: req-stats')).toBeInTheDocument()
  })
})
