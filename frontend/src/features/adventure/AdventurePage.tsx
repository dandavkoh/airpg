import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams, useSearchParams } from 'react-router'
import { useCalendar, useHistory, usePickUp, useRecentTurns, useScene, type SceneView } from '../../api/queries/adventure'
import { ApiError, isAbort } from '../../api/client'
import { useCampaign } from '../../api/queries/campaigns'
import { useGameMaster } from '../../api/queries/rules'
import { Button, buttonClass } from '../../design/primitives/Button'
import { EmptyState } from '../../design/primitives/EmptyState'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Skeleton } from '../../design/primitives/Skeleton'
import { ACTION_PARAM } from '../../lib/actionDraft'
import { CHOICE_PARAM, choiceOf } from '../../lib/choice'
import { ActionInput } from './ActionInput'
import type { NameOf } from './describeChange'
import { completedParagraphs, paragraphs } from './paragraphs'
import { ScenePanel } from './ScenePanel'
import { StoryLog } from './StoryLog'
import { SuggestionsButton } from './SuggestionsButton'
import { TurnProgress } from './TurnProgress'
import { useFitViewport } from './useFitViewport'
import { useTurn } from './useTurn'
import { useTravel } from './useTravel'
import { MoveProgress } from './MoveProgress'
import { CommandResult } from './CommandResult'
import { useSlashCommand, type CommandOutput } from './useSlashCommand'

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
  const gameMaster = useGameMaster(campaignId)
  const runCommand = useSlashCommand(campaignId, scene, calendar)
  const [output, setOutput] = useState<CommandOutput | null>(null)
  const [commandBusy, setCommandBusy] = useState(false)
  const onCommand = (text: string) => {
    setCommandBusy(true)
    void runCommand(text)
      .then(setOutput)
      .finally(() => setCommandBusy(false))
  }
  const { move, steps, travel, cancel: cancelMove } = useTravel(campaignId)
  const recent = useRecentTurns(campaignId)
  const pickUp = usePickUp(campaignId)
  const [view, setView] = useState<View>('story')
  const [params, setParams] = useSearchParams()
  // FP-182: "Cast" in the spell list drafts the action here; the parameter is read once, then dropped
  const [draft] = useState(() => params.get(ACTION_PARAM))
  useEffect(() => {
    if (draft === null) return
    setParams(
      (current) => {
        const next = new URLSearchParams(current)
        next.delete(ACTION_PARAM)
        return next
      },
      { replace: true },
    )
  }, [draft, setParams])
  const [fitRef, fitStyle] = useFitViewport<HTMLDivElement>()
  const busy = turn.live !== null || move.isPending || commandBusy
  const language = scene.language

  // FP-020: a blocked turn or move opens the waiting choice (the campaign layout shows the dialog)
  const turnFailure = turn.failure
  const shownLock = useRef<unknown>(null) // `setParams` changes with the URL; open once per failure
  useEffect(() => {
    if (!isLock(turnFailure) || shownLock.current === turnFailure) return
    shownLock.current = turnFailure
    setParams({ [CHOICE_PARAM]: choiceOf(turnFailure.detail) })
  }, [turnFailure, setParams])

  const onMove = (exitId: string) =>
    travel(exitId, {
      onSuccess: () => setView('story'),
      onError: (error) => {
        if (isLock(error)) setParams({ [CHOICE_PARAM]: choiceOf(error.detail) })
      },
    })
  const onPickUp = (thingId: string, count: number) => pickUp.mutate({ thingId, actorId: scene.player.id, count })

  const names = new Map<string, string>([
    [scene.player.id, scene.player.name],
    [scene.location.id, scene.location.name],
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
            turns={[...(recent.data ?? []), ...turn.finished]}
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
              language={language}
            />
          )}
          {output && <CommandResult output={output} onClose={() => setOutput(null)} />}
          {scene.player.is_dead ? (
            <EmptyState
              title={t('adventure.gameOver.title')}
              description={t('adventure.gameOver.description')}
              action={
                <Link to={`/campaigns/${encodeURIComponent(campaignId)}/snapshots`} className={buttonClass()}>
                  {t('adventure.gameOver.restore')}
                </Link>
              }
            />
          ) : (
            <ActionInput
              onCommand={onCommand}
              gameMaster={gameMaster}
              busy={busy}
              kept={turn.kept ?? draft}
              onSubmit={(text) => void turn.submit(text)}
              abilities={scene.player.abilities}
              spells={scene.spells}
              language={scene.language}
              tools={<SuggestionsButton campaignId={campaignId} language={scene.language} busy={busy} onPick={(text) => void turn.submit(text)} />}
            />
          )}
        </section>
        <aside
          aria-label={t('adventure.view.scene')}
          className={`min-h-0 overflow-y-auto rounded-lg border border-border-subtle bg-surface-raised p-4 ${
            sceneVisible ? 'block' : 'hidden md:block'
          }`}
        >
          {move.isPending && <MoveProgress steps={steps} onCancel={cancelMove} />}
          {move.isError && !isLock(move.error) && !isAbort(move.error) && <ErrorState error={move.error} />}
          {pickUp.isError && <ErrorState error={pickUp.error} />}
          <ScenePanel
            campaignId={campaignId}
            scene={scene}
            calendar={calendar}
            onMove={onMove}
            onPickUp={onPickUp}
            busy={busy || pickUp.isPending}
            moving={move.isPending ? (move.variables?.exitId ?? null) : null}
          />
        </aside>
      </div>
    </div>
  )
}
