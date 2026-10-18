import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { createBrowserRouter, RouterProvider, type RouteObject } from 'react-router'
import { ThemeProvider } from '../design/theme/ThemeProvider'
import { ToastProvider } from '../design/primitives/ToastProvider'
import { AppShell } from './AppShell'
import { ErrorPage } from './ErrorPage'

// Dev only: the design showcase never reaches the production bundle (dead branch).
const devRoutes: RouteObject[] = import.meta.env.DEV
  ? [{ path: '/_design', lazy: async () => ({ Component: (await import('../design/demo/DesignPage')).DesignPage }) }]
  : []

export const routes: RouteObject[] = [{ path: '/', element: <AppShell />, errorElement: <ErrorPage /> }, ...devRoutes]

const queryClient = new QueryClient()
const router = createBrowserRouter(routes)

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <ToastProvider>
          <RouterProvider router={router} />
        </ToastProvider>
      </ThemeProvider>
    </QueryClientProvider>
  )
}
