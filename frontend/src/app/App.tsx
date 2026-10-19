import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { createBrowserRouter, RouterProvider, type RouteObject } from 'react-router'
import { ApiError } from '../api/client'
import { ToastProvider } from '../design/primitives/ToastProvider'
import { ThemeProvider } from '../design/theme/ThemeProvider'
import { AdventurePage } from '../features/adventure/AdventurePage'
import { CampaignsPage } from '../features/campaigns/CampaignsPage'
import { CharacterPage } from '../features/character/CharacterPage'
import { SnapshotsPage } from '../features/campaigns/SnapshotsPage'
import { DiagnosticsPage } from '../features/diagnostics/DiagnosticsPage'
import { FactionsPage } from '../features/factions/FactionsPage'
import { GameMasterPage } from '../features/game-master/GameMasterPage'
import { LorebooksPage } from '../features/lorebooks/LorebooksPage'
import { MapPage } from '../features/map/MapPage'
import { NewGamePage } from '../features/new-game/NewGamePage'
import { PartyPage } from '../features/party/PartyPage'
import { QuestsPage } from '../features/quests/QuestsPage'
import { RelationshipsPage } from '../features/relationships/RelationshipsPage'
import { RulesPage } from '../features/rules/RulesPage'
import { SettingsPage } from '../features/settings/SettingsPage'
import { StatsPage } from '../features/stats/StatsPage'
import { StoryToolsPage } from '../features/story/StoryToolsPage'
import { CampaignCalendarPage } from '../features/world-profiles/CampaignCalendarPage'
import { WorldNewsPage } from '../features/world-news/WorldNewsPage'
import { WorldProfileEditorPage } from '../features/world-profiles/WorldProfileEditorPage'
import { WorldProfilesPage } from '../features/world-profiles/WorldProfilesPage'
import { AppShell } from './AppShell'
import { CampaignLayout } from './CampaignLayout'
import { ErrorPage } from './ErrorPage'
import { NotFoundPage } from './NotFoundPage'

// Dev only: the design showcase never reaches the production bundle (dead branch).
const devRoutes: RouteObject[] = import.meta.env.DEV
  ? [{ path: '/_design', lazy: async () => ({ Component: (await import('../design/demo/DesignPage')).DesignPage }) }]
  : []

export const routes: RouteObject[] = [
  {
    path: '/',
    element: <AppShell />,
    errorElement: <ErrorPage />,
    // the inner boundary keeps header, navigation and AI banner when a screen fails
    children: [
      {
        errorElement: <ErrorPage />,
        children: [
          { index: true, element: <CampaignsPage /> },
          { path: 'new', element: <NewGamePage /> },
          {
            path: 'campaigns/:campaignId',
            element: <CampaignLayout />,
            children: [
              { index: true, element: <AdventurePage /> },
              { path: 'character', element: <CharacterPage /> },
              { path: 'characters/:actorId', element: <CharacterPage /> },
              { path: 'map', element: <MapPage /> },
              { path: 'news', element: <WorldNewsPage /> },
              { path: 'party', element: <PartyPage /> },
              { path: 'factions', element: <FactionsPage /> },
              { path: 'quests', element: <QuestsPage /> },
              { path: 'relationships', element: <RelationshipsPage /> },
              { path: 'story', element: <StoryToolsPage /> },
              { path: 'lorebooks', element: <LorebooksPage /> },
              { path: 'stats', element: <StatsPage /> },
              { path: 'game-master', element: <GameMasterPage /> },
              { path: 'calendar', element: <CampaignCalendarPage /> },
              { path: 'rules', element: <RulesPage /> },
            ],
          },
          { path: 'campaigns/:campaignId/snapshots', element: <SnapshotsPage /> },
          { path: 'world-profiles', element: <WorldProfilesPage /> },
          { path: 'world-profiles/new', element: <WorldProfileEditorPage /> },
          { path: 'world-profiles/:profileId', element: <WorldProfileEditorPage /> },
          { path: 'settings', element: <SettingsPage /> },
          { path: 'diagnostics', element: <DiagnosticsPage /> },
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
