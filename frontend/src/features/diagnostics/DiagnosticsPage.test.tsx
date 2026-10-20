import { screen, within } from '@testing-library/react'
import { delay, http, HttpResponse } from 'msw'
import { describe, expect, test } from 'vitest'
import { aiHealth, api, problem, renderApp, server } from '../../test/renderApp'

const health = { status: 'degraded', version: '0.1.0', data_dir_writable: false, ai: 'misconfigured' } as const

describe('DiagnosticsPage', () => {
  test('[FP-152] shows skeletons while loading', async () => {
    server.use(http.get(api('/health'), async () => { await delay('infinite'); return HttpResponse.json(health) }))
    renderApp('/diagnostics')
    expect(await screen.findAllByText('Loading…')).not.toHaveLength(0)
  })

  test('[FP-152] shows version, data folder and AI status with providers and routes, never keys', async () => {
    server.use(
      http.get(api('/health'), () => HttpResponse.json(health)),
      http.get(api('/ai/health'), () =>
        HttpResponse.json({ ...aiHealth('configured'), routes: { narration: 'local', generation: null } }),
      ),
    )
    renderApp('/diagnostics')
    const backend = await screen.findByRole('region', { name: 'Backend' })
    expect(await within(backend).findByText('0.1.0')).toBeInTheDocument()
    expect(within(backend).getByText('Degraded')).toBeInTheDocument()
    expect(within(backend).getByText('Not writable')).toBeInTheDocument()
    const ai = screen.getByRole('region', { name: 'AI' })
    expect(await within(ai).findByText('Configured')).toBeInTheDocument()
    expect(within(ai).getByRole('listitem')).toHaveTextContent('local · ollama/llama3')
    expect(within(ai).getByText('narration').nextSibling).toHaveTextContent('local')
    expect(within(ai).getByText('generation').nextSibling).toHaveTextContent('Default')
  })

  test('[FP-152] an unconfigured AI lists no providers but the configuration errors', async () => {
    server.use(
      http.get(api('/health'), () => HttpResponse.json(health)),
      http.get(api('/ai/health'), () => HttpResponse.json(aiHealth('misconfigured'))),
    )
    renderApp('/diagnostics')
    const ai = await screen.findByRole('region', { name: 'AI' })
    expect(await within(ai).findByText('Invalid configuration')).toBeInTheDocument()
    expect(within(ai).getByText('No provider configured.')).toBeInTheDocument()
    expect(within(ai).getByText('AI_PROVIDERS is not valid JSON')).toBeInTheDocument()
  })

  test('[FP-152] each failed part shows its own error and request id', async () => {
    server.use(
      http.get(api('/health'), () => problem(500, 'internal_error', 'req-h')),
      http.get(api('/ai/health'), () => problem(500, 'internal_error', 'req-ai')),
    )
    renderApp('/diagnostics')
    expect(await within(await screen.findByRole('region', { name: 'Backend' })).findByText('Request ID: req-h')).toBeInTheDocument()
    expect(await within(screen.getByRole('region', { name: 'AI' })).findByText('Request ID: req-ai')).toBeInTheDocument()
  })
})
