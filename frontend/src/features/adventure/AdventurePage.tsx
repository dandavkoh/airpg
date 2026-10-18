import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router'
import { useCalendar, useHistory, useMove, useScene, type SceneView } from '../../api/queries/adventure'
import { ApiError } from '../../api/client'
import { useCampaign } from '../../api/queries/campaigns'
import { Button } from '../../design/primitives/Button'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Skeleton } from '../../design/primitives/Skeleton'
import { useTheme } from '../../design/theme/useTheme'
import { ActionInput } from './ActionInput'
import type { NameOf } from './describeChange'
import { LockDialog, lockKindOf, type LockKind } from './LockDialog'
import { completedParagraphs, paragraphs } from './paragraphs'
import { ScenePanel } from './ScenePanel'
import { StoryLog } from './StoryLog'
import { TurnProgress } from './TurnProgress'
import { useFitViewport } from './useFitViewport'
import { useTurn } from './useTurn'

type View = 'story' | 'scene'

const isLock = (error: unknown): error is ApiError => error instanceof ApiError && error.code === 'pending_choice'

/** Route `/campaigns/:campaignId`: read, act, understand the result (F4). */
export function AdventurePage() {
  const { campaignId = '' } = useParams()
  const { t } = useTranslation()
  const campaign = useCampaign(campaignId)
  const scene = useScene(campaignId)
  const history = useHistory(campaignId)
  const calendar = useCalendar(campaignId)
  useCampaignTheme(campaignId, scene.data)

  if (scene.isError || history.isError) {
    const error = scene.error ?? history.error
    return (
      <ErrorState
        error={error}
        onRetry={() => {
          void scene.refetch()
          void history.refetch()
        }}
      />
    )
  }
  if (!scene.data || !history.data) {
    return (
      <div className="flex flex-col gap-4">
        <h1 className="sr-only">{t('adventure.loading')}</h1>
        <Skeleton lines={6} />
      </div>
    )
  }
  return (
    <Adventure
      key={campaignId}
      campaignId={campaignId}
      name={campaign.data?.name ?? ''}
      scene={scene.data}
      entries={history.data}
      calendar={calendar.data}
    />
  )
}

/** The page runs in the campaign's theme: world profile, or the player's override (NF-15). */
function useCampaignTheme(campaignId: string, scene: SceneView | undefined) {
  const { setCampaign } = useTheme()
  const worldTheme = scene?.ui_theme ?? null
  const known = scene !== undefined
  useEffect(() => {
    if (!known) return
    setCampaign({ campaignId, worldTheme })
    return () => setCampaign(null)
  }, [campaignId, worldTheme, known, setCampaign])
}

interface AdventureProps {
  campaignId: string
  name: string
  scene: SceneView
  entries: Parameters<typeof StoryLog>[0]['entries']
  calendar: Parameters<typeof ScenePanel>[0]['calendar']
}

function Adventure({ campaignId, name, scene, entries, calendar }: AdventureProps) {
  const { t } = useTranslation()
  const turn = useTurn(campaignId)
  const move = useMove(campaignId)
  const [view, setView] = useState<View>('story')
  const [moveLock, setMoveLock] = useState<LockKind | null>(null)
  const [dismissed, setDismissed] = useState<ApiError | null>(null)
  const [fitRef, fitStyle] = useFitViewport<HTMLDivElement>()
  const busy = turn.live !== null || move.isPending
  const language = scene.language

  const turnLock = isLock(turn.failure) && turn.failure !== dismissed ? lockKindOf(turn.failure.detail) : null
  const lock = moveLock ?? turnLock
  const closeLock = () => {
    setMoveLock(null)
    setDismissed(turn.failure)
  }

  const onMove = (exitId: string) =>
    move.mutate(exitId, {
      onSuccess: () => setView('story'),
      onError: (error) => {
        if (isLock(error)) setMoveLock(lockKindOf(error.detail))
      },
    })

  const names = new Map<string, string>([
    [scene.player.id, scene.player.name],
    ...scene.present.map((actor) => [actor.id, actor.name] as const),
    ...scene.things.map(({ thing }) => [thing.id, thing.name] as const),
  ])
  const nameOf: NameOf = (id) => (id ? (names.get(id) ?? id) : '')

  // screen readers hear each finished paragraph once, not every streamed word (frontend/AGENTS.md §8)
  const lastFinished = turn.finished.at(-1)
  const announced = turn.live
    ? completedParagraphs(turn.live.narration).at(-1)
    : lastFinished && paragraphs(lastFinished.narration).at(-1)

  const sceneVisible = view === 'scene'
  return (
    <div ref={fitRef} style={fitStyle} className="flex min-h-80 flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl">{name || scene.location.name}</h1>
        <nav aria-label={t('adventure.views')} className="flex gap-1 md:hidden">
          {(['story', 'scene'] as const).map((option) => (
            <Button
              key={option}
              variant={view === option ? 'primary' : 'ghost'}
              aria-pressed={view === option}
              onClick={() => setView(option)}
            >
              {t(`adventure.view.${option}`)}
            </Button>
          ))}
        </nav>
      </div>
      <div className="grid min-h-0 grow gap-4 md:grid-cols-[minmax(0,1fr)_18rem]">
        <section
          aria-label={t('adventure.story')}
          className={`min-h-0 flex-col gap-3 ${sceneVisible ? 'hidden md:flex' : 'flex'}`}
        >
          <StoryLog
            campaignId={campaignId}
            entries={entries}
            language={language}
            live={turn.live}
            finished={turn.finished}
            nameOf={nameOf}
            shown={!sceneVisible}
          />
          <div aria-live="polite" className="sr-only" lang={language}>
            {announced}
          </div>
          {turn.failure && !isLock(turn.failure) && (
            <ErrorState
              error={turn.failure}
              onRetry={turn.kept ? () => void turn.submit(turn.kept ?? '') : undefined}
            />
          )}
          {turn.live && (
            <TurnProgress
              live={turn.live}
              onCancel={() => void turn.cancel()}
              onAnswer={(value) => void turn.answer(value)}
            />
          )}
          <ActionInput busy={busy} kept={turn.kept} onSubmit={(text) => void turn.submit(text)} />
        </section>
        <aside
          aria-label={t('adventure.view.scene')}
          className={`min-h-0 overflow-y-auto rounded-lg border border-border-subtle bg-surface-raised p-4 ${
            sceneVisible ? 'block' : 'hidden md:block'
          }`}
        >
          {move.isError && !isLock(move.error) && <ErrorState error={move.error} />}
          <ScenePanel
            scene={scene}
            calendar={calendar}
            onMove={onMove}
            busy={busy}
            moving={move.isPending ? (move.variables ?? null) : null}
          />
        </aside>
      </div>
      <LockDialog campaignId={campaignId} kind={lock} language={language} onClose={closeLock} />
    </div>
  )
}
