import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { createBrowserRouter, RouterProvider, type RouteObject } from 'react-router'
import { ApiError } from '../api/client'
import { Skeleton } from '../design/primitives/Skeleton'
import { ToastProvider } from '../design/primitives/ToastProvider'
import { ThemeProvider } from '../design/theme/ThemeProvider'
import { AdventurePage } from '../features/adventure/AdventurePage'
import { CampaignsPage } from '../features/campaigns/CampaignsPage'
import { AppShell } from './AppShell'
import { CampaignLayout } from './CampaignLayout'
import { ErrorPage } from './ErrorPage'
import { NotFoundPage } from './NotFoundPage'

// F8: screens beyond the campaign list and the adventure view load on demand (first paint, roadmap F8).

// Dev only: the design showcase never reaches the production bundle (dead branch).
const devRoutes: RouteObject[] = import.meta.env.DEV
  ? [{ path: '/_design', lazy: async () => ({ Component: (await import('../design/demo/DesignPage')).DesignPage }) }]
  : []

export const routes: RouteObject[] = [
  {
    path: '/',
    element: <AppShell />,
    // while a screen loaded on demand arrives on the first visit
    hydrateFallbackElement: <Skeleton />,
    errorElement: <ErrorPage />,
    // the inner boundary keeps header, navigation and AI banner when a screen fails
    children: [
      {
        errorElement: <ErrorPage />,
        children: [
          { index: true, element: <CampaignsPage /> },
          { path: 'new', lazy: () => import('../features/new-game/NewGamePage').then((m) => ({ Component: m.NewGamePage })) },
          {
            path: 'campaigns/:campaignId',
            element: <CampaignLayout />,
            children: [
              { index: true, element: <AdventurePage /> },
              { path: 'character', lazy: () => import('../features/character/CharacterPage').then((m) => ({ Component: m.CharacterPage })) },
              { path: 'characters/:actorId', lazy: () => import('../features/character/CharacterPage').then((m) => ({ Component: m.CharacterPage })) },
              { path: 'map', lazy: () => import('../features/map/MapPage').then((m) => ({ Component: m.MapPage })) },
              { path: 'news', lazy: () => import('../features/world-news/WorldNewsPage').then((m) => ({ Component: m.WorldNewsPage })) },
              { path: 'party', lazy: () => import('../features/party/PartyPage').then((m) => ({ Component: m.PartyPage })) },
              { path: 'factions', lazy: () => import('../features/factions/FactionsPage').then((m) => ({ Component: m.FactionsPage })) },
              { path: 'quests', lazy: () => import('../features/quests/QuestsPage').then((m) => ({ Component: m.QuestsPage })) },
              { path: 'relationships', lazy: () => import('../features/relationships/RelationshipsPage').then((m) => ({ Component: m.RelationshipsPage })) },
              { path: 'story', lazy: () => import('../features/story/StoryToolsPage').then((m) => ({ Component: m.StoryToolsPage })) },
              { path: 'lorebooks', lazy: () => import('../features/lorebooks/LorebooksPage').then((m) => ({ Component: m.LorebooksPage })) },
              { path: 'stats', lazy: () => import('../features/stats/StatsPage').then((m) => ({ Component: m.StatsPage })) },
              { path: 'game-master', lazy: () => import('../features/game-master/GameMasterPage').then((m) => ({ Component: m.GameMasterPage })) },
              { path: 'calendar', lazy: () => import('../features/world-profiles/CampaignCalendarPage').then((m) => ({ Component: m.CampaignCalendarPage })) },
              { path: 'rules', lazy: () => import('../features/rules/RulesPage').then((m) => ({ Component: m.RulesPage })) },
            ],
          },
          { path: 'campaigns/:campaignId/snapshots', lazy: () => import('../features/campaigns/SnapshotsPage').then((m) => ({ Component: m.SnapshotsPage })) },
          { path: 'world-profiles', lazy: () => import('../features/world-profiles/WorldProfilesPage').then((m) => ({ Component: m.WorldProfilesPage })) },
          { path: 'world-profiles/new', lazy: () => import('../features/world-profiles/WorldProfileEditorPage').then((m) => ({ Component: m.WorldProfileEditorPage })) },
          { path: 'world-profiles/:profileId', lazy: () => import('../features/world-profiles/WorldProfileEditorPage').then((m) => ({ Component: m.WorldProfileEditorPage })) },
          { path: 'settings', lazy: () => import('../features/settings/SettingsPage').then((m) => ({ Component: m.SettingsPage })) },
          { path: 'diagnostics', lazy: () => import('../features/diagnostics/DiagnosticsPage').then((m) => ({ Component: m.DiagnosticsPage })) },
          { path: '*', element: <NotFoundPage /> },
        ],
      },
    ],
  },
  ...devRoutes,
]

const MAX_RETRIES = 2

/** Client errors (4xx) will not change on a retry; network and server errors might. */
const retryTransient = (failures: number, error: unknown): boolean =>
  failures < MAX_RETRIES && !(error instanceof ApiError && error.status >= 400 && error.status < 500)

export const createQueryClient = (retry: typeof retryTransient | false = retryTransient): QueryClient =>
  new QueryClient({ defaultOptions: { queries: { retry } } })

export function Providers({ client, children }: { client: QueryClient; children: ReactNode }) {
  return (
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <ToastProvider>{children}</ToastProvider>
      </ThemeProvider>
    </QueryClientProvider>
  )
}

const queryClient = createQueryClient()
const router = createBrowserRouter(routes)

export function App() {
  return (
    <Providers client={queryClient}>
      <RouterProvider router={router} />
    </Providers>
  )
}
