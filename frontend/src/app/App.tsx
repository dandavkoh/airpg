import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { createBrowserRouter, RouterProvider, type RouteObject } from 'react-router'
import { AppShell } from './AppShell'
import { ErrorPage } from './ErrorPage'

export const routes: RouteObject[] = [{ path: '/', element: <AppShell />, errorElement: <ErrorPage /> }]

const queryClient = new QueryClient()
const router = createBrowserRouter(routes)

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  )
}
