import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { describe, expect, test, vi } from 'vitest'
import { ApiError } from '../api/client'
import i18n from '../i18n'
import { aiHealth, api, problem, renderApp, server } from '../test/renderApp'
import { ErrorPage } from './ErrorPage'

describe('AppShell', () => {
  test('[NF-12] renders the shell in the UI language', async () => {
    await i18n.changeLanguage('de')
    renderApp('/')
    expect(screen.getByRole('link', { name: 'Zum Inhalt springen' })).toHaveAttribute('href', '#main')
    expect(await screen.findByRole('heading', { level: 1, name: 'Kampagnen' })).toBeInTheDocument()
    expect(document.documentElement.lang).toBe('de')
    await i18n.changeLanguage('en')
  })

  test('[NF-06] the navigation reaches every screen and marks the current one', async () => {
    renderApp('/')
    const nav = screen.getByRole('navigation', { name: 'Main' })
    expect(within(nav).getByRole('link', { name: 'Campaigns' })).toHaveAttribute('aria-current', 'page')
    server.use(http.get(api('/health'), () => HttpResponse.json({ status: 'ok', version: '0.1.0', data_dir_writable: true, ai: 'configured' })))
    await userEvent.click(within(nav).getByRole('link', { name: 'Diagnostics' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Diagnostics' })).toBeInTheDocument()
    expect(within(nav).getByRole('link', { name: 'Diagnostics' })).toHaveAttribute('aria-current', 'page')
    await userEvent.click(within(nav).getByRole('link', { name: 'Settings' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Settings' })).toBeInTheDocument()
  })

  test('[NF-06] an unknown address shows "not found" inside the shell', async () => {
    await renderApp('/no/such/page').settled()
    expect(screen.getByRole('heading', { level: 1, name: 'Page not found' })).toBeInTheDocument()
    expect(screen.getByRole('navigation', { name: 'Main' })).toBeInTheDocument()
  })

  test('[TI-07] a route error shows the message for its code and the request id', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    const boom = () => {
      throw new ApiError({ status: 503, code: 'ai_unavailable', title: 'x', requestId: 'req-9' })
    }
    const router = createMemoryRouter([{ path: '/', loader: boom, element: null, errorElement: <ErrorPage /> }])
    render(<RouterProvider router={router} />)
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('The AI cannot be reached right now.')
    expect(alert).toHaveTextContent('Request ID: req-9')
  })
})

describe('AiStatusBanner', () => {
  test('[FP-152] says the AI is not configured and links to the diagnostics', async () => {
    server.use(http.get(api('/ai/health'), () => HttpResponse.json(aiHealth('unconfigured'))))
    renderApp('/')
    const banner = await screen.findByText(/The AI is not configured/)
    expect(banner.closest('[role="status"]')).not.toBeNull()
    expect(screen.getByRole('link', { name: 'Show diagnostics' })).toHaveAttribute('href', '/diagnostics')
  })

  test('[FP-152] says the configuration is invalid', async () => {
    server.use(http.get(api('/ai/health'), () => HttpResponse.json(aiHealth('misconfigured'))))
    renderApp('/')
    expect(await screen.findByText(/The AI configuration is invalid/)).toBeInTheDocument()
  })

  test('[FP-152] stays hidden when the AI is configured or its status is unknown', async () => {
    await renderApp('/').settled()
    expect(screen.queryByRole('link', { name: 'Show diagnostics' })).not.toBeInTheDocument()
    cleanup()

    server.use(http.get(api('/ai/health'), () => problem(500, 'internal_error')))
    await renderApp('/').settled()
    expect(screen.queryByRole('link', { name: 'Show diagnostics' })).not.toBeInTheDocument()
  })
})
