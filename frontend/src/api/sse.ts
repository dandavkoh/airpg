import { API_BASE, apiRequest } from './client'
import type { components } from './schema'

export type TurnRecord = components['schemas']['TurnRecord']
export type ProgressEvent = components['schemas']['ProgressEvent']

/** One SSE event as sent (architecture §9.3); interpreting `data` is the caller's job. */
export interface TurnEvent {
  type: string
  data: unknown
}

const EVENT_TYPES = [
  'status',
  'roll',
  'attack',
  'narration_delta',
  'awaiting_input',
  'turn_completed',
  'turn_failed',
] as const
const FINAL_EVENTS: ReadonlySet<string> = new Set(['turn_completed', 'turn_failed'])
const PROGRESS_ENDS: ReadonlySet<string> = new Set(['done', 'failed'])
export const MAX_RECONNECTS = 3
export const RECONNECT_DELAY_MS = 1000

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

function parse(raw: string): unknown {
  try {
    return JSON.parse(raw)
  } catch {
    return raw
  }
}

/** Open the stream once; resolves when it ends, either with a final event or by breaking off. */
function listen(
  url: string,
  onEvent: (event: TurnEvent) => void,
  signal?: AbortSignal,
  types: readonly string[] = EVENT_TYPES,
  isFinal: (event: TurnEvent) => boolean = (event) => FINAL_EVENTS.has(event.type),
): Promise<void> {
  return new Promise((resolve) => {
    const source = new EventSource(url)
    const close = () => {
      source.close()
      signal?.removeEventListener('abort', close)
      resolve()
    }
    for (const type of types) {
      source.addEventListener(type, (message) => {
        const event = { type, data: parse(message.data) }
        onEvent(event)
        if (isFinal(event)) close()
      })
    }
    source.onerror = close // dropped or refused: the GET below decides what happened
    signal?.addEventListener('abort', close)
  })
}

/**
 * Follows a turn's event stream and returns the turn as the backend stores it. The stream is not the
 * truth (frontend/AGENTS.md §5): whenever it ends, the final state is fetched with GET; a turn still
 * `running` after a break-off is reconnected (the backend replays earlier events) up to MAX_RECONNECTS.
 */
export async function followTurn(
  campaignId: string,
  turnId: string,
  onEvent: (event: TurnEvent) => void,
  signal?: AbortSignal,
  /** Before each (re)connect: the backend replays earlier events, so what they built starts over. */
  onConnect?: () => void,
): Promise<TurnRecord> {
  const path = `/campaigns/${encodeURIComponent(campaignId)}/turns/${encodeURIComponent(turnId)}`
  for (let attempt = 0; ; attempt++) {
    onConnect?.()
    await listen(`${API_BASE}${path}/events`, onEvent, signal)
    signal?.throwIfAborted()
    const turn = await apiRequest<TurnRecord>(path, { signal })
    if (turn.status !== 'running' || attempt >= MAX_RECONNECTS) return turn
    await sleep(RECONNECT_DELAY_MS * (attempt + 1))
  }
}

const isProgressEvent = (data: unknown): data is ProgressEvent =>
  typeof data === 'object' && data !== null && 'step' in data && typeof data.step === 'string'

/**
 * Follows a generation's progress (TI-14) until `done`/`failed`, a break-off or the abort. Display only:
 * the generating request's own answer decides what happened. Resolves when the stream ends.
 */
export function followProgress(
  progressId: string,
  onEvent: (event: ProgressEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const url = `${API_BASE}/progress/${encodeURIComponent(progressId)}/events`
  return listen(
    url,
    ({ data }) => {
      if (isProgressEvent(data)) onEvent(data)
    },
    signal,
    ['progress'],
    ({ data }) => isProgressEvent(data) && PROGRESS_ENDS.has(data.step),
  )
}
