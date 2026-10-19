import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Navigate } from 'react-router'
import { useStartCampaign } from '../../api/queries/campaigns'
import type { WorldProfileEntry } from '../../api/queries/worldProfiles'
import { followProgress, type ProgressEvent } from '../../api/sse'
import { characterOf, STEPS, stepOf, type Draft, type Step } from './draft'
import { fieldMessages } from '../../lib/fieldErrors'
import { CharacterStep } from './CharacterStep'
import { GenerationProgress } from './GenerationProgress'
import { PointsStep } from './PointsStep'
import { StepList } from './StepList'
import { SummaryStep } from './SummaryStep'
import { WorldStep } from './WorldStep'

// by name: fetch's DOMException may come from another realm than the page's (tests, workers)
const isAbort = (error: unknown) => error instanceof Error && error.name === 'AbortError'

/** Holds the draft across the steps and runs the generation (SSE progress, abort) once it is sent. */
export function NewGameWizard({ profiles }: { profiles: readonly [WorldProfileEntry, ...WorldProfileEntry[]] }) {
  const { t, i18n } = useTranslation()
  const [draft, setDraft] = useState<Draft>(() => ({
    profileId: profiles[0].profile.id,
    name: '',
    language: i18n.resolvedLanguage ?? 'en',
    character: characterOf(profiles[0]),
  }))
  const [step, setStep] = useState<Step>('world')
  const [moved, setMoved] = useState(false)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [events, setEvents] = useState<ProgressEvent[]>([])
  const start = useStartCampaign()
  const running = useRef<AbortController | null>(null)
  useEffect(() => () => running.current?.abort(), []) // leaving the page cancels the generation

  const profile = profiles.find((entry) => entry.profile.id === draft.profileId) ?? profiles[0]
  const go = (next: Step) => {
    setStep(next)
    setMoved(true)
  }
  const offset = (by: number) => () => go(STEPS[STEPS.indexOf(step) + by] ?? step)

  const begin = () => {
    const abort = new AbortController()
    running.current = abort
    const progressId = crypto.randomUUID()
    setEvents([])
    setErrors({})
    void followProgress(progressId, (event) => setEvents((list) => [...list, event]), abort.signal)
    start.mutate(
      {
        request: { name: draft.name, world_profile_id: draft.profileId, language: draft.language, character: draft.character },
        progressId,
        signal: abort.signal,
      },
      {
        onSettled: () => abort.abort(), // closes the progress stream
        onError: (error) => {
          const fields = fieldMessages(error, t)
          const first = Object.keys(fields)[0]
          if (first === undefined) return
          setErrors(fields)
          go(stepOf(first))
        },
      },
    )
  }

  if (start.isPending) return <GenerationProgress events={events} onCancel={() => running.current?.abort()} />
  // the intro is the first entry of the adventure's story (FP-027)
  if (start.isSuccess) return <Navigate to={`/campaigns/${encodeURIComponent(start.data.campaign.id)}`} replace />

  const shared = { draft, onChange: setDraft, errors, onErrors: setErrors, focusHeading: moved }
  return (
    <div className="flex flex-col gap-6">
      <StepList current={step} />
      {step === 'world' && <WorldStep {...shared} profiles={profiles} profile={profile} onNext={offset(1)} />}
      {step === 'character' && <CharacterStep {...shared} profile={profile} onNext={offset(1)} onBack={offset(-1)} />}
      {step === 'points' && <PointsStep {...shared} onNext={offset(1)} onBack={offset(-1)} />}
      {step === 'summary' && (
        <SummaryStep
          {...shared}
          profile={profile}
          onStart={begin}
          onBack={offset(-1)}
          cancelled={isAbort(start.error)}
          failure={start.isError && !isAbort(start.error) && Object.keys(errors).length === 0 ? start.error : null}
        />
      )}
    </div>
  )
}
