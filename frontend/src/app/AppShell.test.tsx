import { render, screen } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { describe, expect, test, vi } from 'vitest'
import { ApiError } from '../api/client'
import i18n from '../i18n'
import { routes } from './App'
import { ErrorPage } from './ErrorPage'

describe('AppShell', () => {
  test('[NF-12] renders the empty shell in the UI language', async () => {
    await i18n.changeLanguage('de')
    render(<RouterProvider router={createMemoryRouter(routes)} />)
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('AI RPG')
    expect(screen.getByRole('link', { name: 'Zum Inhalt springen' })).toHaveAttribute('href', '#main')
    expect(document.documentElement.lang).toBe('de')
    await i18n.changeLanguage('en')
  })

  test('[TI-07] a route error shows the message for its code and the request id', () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    const boom = () => {
      throw new ApiError({ status: 503, code: 'ai_unavailable', title: 'x', requestId: 'req-9' })
    }
    const router = createMemoryRouter([{ path: '/', loader: boom, element: null, errorElement: <ErrorPage /> }])
    render(<RouterProvider router={router} />)
    return screen.findByRole('alert').then((alert) => {
      expect(alert).toHaveTextContent('The AI cannot be reached right now.')
      expect(alert).toHaveTextContent('Request ID: req-9')
    })
  })
})
