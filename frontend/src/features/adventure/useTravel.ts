import { useEffect, useRef, useState } from 'react'
import { useMove } from '../../api/queries/adventure'
import { followProgress, type ProgressEvent } from '../../api/sse'
import { randomId } from '../../lib/ids'

/**
 * Moves through an exit and follows the generation of unexplored land (TI-14); `cancel` closes the
 * request, so the backend stops generating and nothing changes. Leaving the page cancels as well.
 */
export function useTravel(campaignId: string) {
  const move = useMove(campaignId)
  const [steps, setSteps] = useState<ProgressEvent[]>([])
  const running = useRef<AbortController | null>(null)
  useEffect(() => () => running.current?.abort(), [])

  const travel = (exitId: string, options: Parameters<typeof move.mutate>[1] = {}) => {
    const abort = new AbortController()
    running.current = abort
    const progressId = randomId()
    setSteps([])
    void followProgress(progressId, (event) => setSteps((list) => [...list, event]), abort.signal)
    move.mutate(
      { exitId, progressId, signal: abort.signal },
      {
        ...options,
        onSettled: (...args) => {
          abort.abort() // closes the progress stream
          options.onSettled?.(...args)
        },
      },
    )
  }
  return { move, steps, travel, cancel: () => running.current?.abort() }
}
