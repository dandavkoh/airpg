import type { RolledCheck } from '../../design/effects/DicePlaque'
import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, isAbort, type ErrorCode } from '../../api/client'
import { answerTurn, cancelTurn, startTurn, useInvalidateCampaignState } from '../../api/queries/adventure'
import { followTurn, type TurnEvent, type TurnRecord } from '../../api/sse'
import { usePreference } from '../../design/preferences/usePreference'
import { randomId } from '../../lib/ids'
import { playChime } from '../../lib/sound'
import type { components } from '../../api/schema'

type AwaitingInput = components['schemas']['AwaitingInput']

export type Phase = 'interpreting' | 'rolling' | 'narrating' | 'applying' | 'npc_turns' | 'events' | 'background'

/** The `roll` event (architecture §9.3), shown as it came; label, parts and grades are newer and optional. */
export interface RollEvent extends RolledCheck {
  check: string | null
  die: number
  total: number
  dc: number | null
  outcome: TurnRecord['outcome']
}

/** What the stream showed of the running turn; the GET afterwards is the truth. */
export interface LiveTurn {
  id: string
  text: string
  phase: Phase | null
  narration: string
  roll: RollEvent | null
  awaiting: AwaitingInput | null
}

/** Reload survival: the running turn's id and text per campaign, in this tab only (UI state). */
const storageKey = (campaignId: string) => `running-turn:${campaignId}`

interface Pending {
  id: string
  text: string
}

function readPending(campaignId: string): Pending | null {
  try {
    const raw = sessionStorage.getItem(storageKey(campaignId))
    const value: unknown = raw ? JSON.parse(raw) : null
    if (typeof value === 'object' && value !== null && 'id' in value && 'text' in value) {
      const { id, text } = value
      if (typeof id === 'string' && typeof text === 'string') return { id, text }
    }
  } catch {
    // blocked or broken storage: nothing to resume
  }
  return null
}

function writePending(campaignId: string, pending: Pending | null): void {
  try {
    if (pending) sessionStorage.setItem(storageKey(campaignId), JSON.stringify(pending))
    else sessionStorage.removeItem(storageKey(campaignId))
  } catch {
    // storage blocked: a reload during the turn then shows the state after it from the history
  }
}

const failureOf = (error: unknown): ApiError =>
  error instanceof ApiError ? error : new ApiError({ status: 0, code: 'network_error', title: String(error) })

/** A turn that failed as a whole; its `code` decides the message (`cancelled` keeps the text). */
const failureOfTurn = (turn: TurnRecord): ApiError =>
  new ApiError({
    status: 0,
    code: (turn.error?.code ?? 'network_error') as ErrorCode, // ponytail: unknown codes fall back to `title`
    title: turn.error?.title ?? turn.status,
  })

const liveOf = (pending: Pending): LiveTurn => ({ ...pending, phase: null, narration: '', roll: null, awaiting: null })

function applyEvent(live: LiveTurn, { type, data }: TurnEvent): LiveTurn {
  const value = typeof data === 'object' && data !== null ? (data as Record<string, unknown>) : {}
  switch (type) {
    case 'status':
      return { ...live, phase: value.phase as Phase, awaiting: null }
    case 'narration_delta':
      return { ...live, narration: live.narration + (typeof value.text === 'string' ? value.text : '') }
    case 'roll':
      return { ...live, roll: value as unknown as RollEvent }
    case 'awaiting_input':
      return { ...live, awaiting: value as unknown as LiveTurn['awaiting'] }
    default:
      return live // attack, turn_completed, turn_failed: the final GET has them in full
  }
}

/**
 * Plays turns (FP-001, FP-016): POST, follow the SSE stream for the live view, then GET the final
 * state and refresh the campaign's queries. Nothing is computed here; the stream only previews.
 */
export function useTurn(campaignId: string) {
  const invalidate = useInvalidateCampaignState(campaignId)
  // a reload during a turn starts with it: the effect below follows it again
  const [resumed] = useState(() => readPending(campaignId))
  const [live, setLive] = useState<LiveTurn | null>(() => resumed && liveOf(resumed))
  const [finished, setFinished] = useState<TurnRecord[]>([])
  const [failure, setFailure] = useState<ApiError | null>(null)
  /** Text of a turn that did not go through, for the input to keep (frontend/AGENTS.md §7). */
  const [kept, setKept] = useState<string | null>(null)
  const abort = useRef<AbortController | null>(null)
  // FP-158: the optional chime once the narration is done (off by default)
  const [sound] = usePreference('completion-sound')
  const soundOn = useRef(sound)
  useEffect(() => {
    soundOn.current = sound
  }, [sound])

  const follow = useCallback(
    async (pending: Pending) => {
      const controller = new AbortController()
      abort.current = controller
      try {
        const turn = await followTurn(
          campaignId,
          pending.id,
          (event) => setLive((current) => (current ? applyEvent(current, event) : current)),
          controller.signal,
          () => setLive(liveOf(pending)),
        )
        writePending(campaignId, null)
        if (turn.status === 'completed') {
          setFinished((turns) => [...turns, turn])
          // §14.1: faster enemies acted first; the action was not carried out and waits in the input
          if (turn.outpaced) setKept(pending.text)
          if (soundOn.current) playChime()
        }
        else {
          setKept(pending.text)
          setFailure(failureOfTurn(turn))
        }
        await invalidate()
      } catch (error) {
        if (isAbort(error)) return // the page went away; a reload resumes from storage
        setKept(pending.text)
        setFailure(failureOf(error))
      } finally {
        if (abort.current === controller) {
          abort.current = null
          setLive(null)
        }
      }
    },
    [campaignId, invalidate],
  )

  // the backend replays the resumed turn's events and the GET gives its final state
  useEffect(() => {
    let active = true // StrictMode mounts twice: only the surviving mount follows
    if (resumed) void Promise.resolve().then(() => (active ? follow(resumed) : undefined))
    return () => {
      active = false
      abort.current?.abort()
    }
  }, [resumed, follow])

  const submit = useCallback(
    async (text: string) => {
      const pending = { id: randomId(), text }
      setFailure(null)
      setKept(null)
      writePending(campaignId, pending)
      try {
        await startTurn(campaignId, pending.id, text)
      } catch (error) {
        writePending(campaignId, null)
        setKept(text)
        setFailure(failureOf(error))
        return
      }
      setLive(liveOf(pending))
      await follow(pending)
    },
    [campaignId, follow],
  )

  const cancel = useCallback(async () => {
    if (!live) return
    try {
      await cancelTurn(campaignId, live.id) // the stream then ends with `cancelled`
    } catch (error) {
      setFailure(failureOf(error)) // 409: it finished first; the stream brings the result
    }
  }, [campaignId, live])

  const answer = useCallback(
    async (value: string) => {
      if (!live) return
      setLive((current) => current && { ...current, awaiting: null })
      try {
        await answerTurn(campaignId, live.id, value)
      } catch (error) {
        setFailure(failureOf(error))
      }
    },
    [campaignId, live],
  )

  return { live, finished, failure, kept, submit, cancel, answer }
}
