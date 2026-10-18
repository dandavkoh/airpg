import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, test, vi } from 'vitest'
import { followTurn, MAX_RECONNECTS, type TurnEvent, type TurnRecord } from './sse'

/** Stand-in for the browser EventSource (jsdom has none); the test drives it by hand. */
class FakeEventSource extends EventTarget {
  static instances: FakeEventSource[] = []
  onerror: (() => void) | null = null
  closed = false
  constructor(readonly url: string) {
    super()
    FakeEventSource.instances.push(this)
  }
  emit(type: string, data: unknown) {
    this.dispatchEvent(new MessageEvent(type, { data: JSON.stringify(data) }))
  }
  breakOff() {
    this.onerror?.()
  }
  close() {
    this.closed = true
  }
}

const TURN_URL = '/api/v1/campaigns/c1/turns/t1'
const turn = (status: TurnRecord['status']) => ({ id: 't1', status }) as TurnRecord
const server = setupServer()
let gets = 0

beforeAll(() => server.listen({ onUnhandledFrame: 'error' }))
beforeEach(() => {
  FakeEventSource.instances = []
  gets = 0
  vi.stubGlobal('EventSource', FakeEventSource)
})
afterEach(() => {
  server.resetHandlers()
  vi.unstubAllGlobals()
  vi.useRealTimers()
})
afterAll(() => server.close())

const serve = (...statuses: TurnRecord['status'][]) =>
  server.use(http.get(TURN_URL, () => HttpResponse.json(turn(statuses[Math.min(gets++, statuses.length - 1)] ?? 'running'))))

const latest = () => {
  const source = FakeEventSource.instances.at(-1)
  if (!source) throw new Error('no stream open')
  return source
}

describe('followTurn', () => {
  test('[TI-07] passes events on and returns the GET state after turn_completed', async () => {
    serve('completed')
    const events: TurnEvent[] = []
    const result = followTurn('c1', 't1', (e) => events.push(e))

    latest().emit('narration_delta', { text: 'Hi' })
    latest().emit('turn_completed', { turn: turn('completed') })

    await expect(result).resolves.toMatchObject({ status: 'completed' })
    expect(latest().url).toBe(`${TURN_URL}/events`)
    expect(latest().closed).toBe(true)
    expect(events.map((e) => e.type)).toEqual(['narration_delta', 'turn_completed'])
    expect(events[0]?.data).toEqual({ text: 'Hi' })
    expect(gets).toBe(1)
  })

  test('[TI-07] a break-off fetches the final state with GET instead of trusting the stream', async () => {
    serve('failed')
    const result = followTurn('c1', 't1', () => {})

    latest().emit('status', { phase: 'narrating' })
    latest().breakOff()

    await expect(result).resolves.toMatchObject({ status: 'failed' })
    expect(FakeEventSource.instances).toHaveLength(1)
  })

  test('[TI-07] a break-off while the turn still runs reconnects, then ends with the GET state', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout'] })
    serve('running', 'completed')
    const result = followTurn('c1', 't1', () => {})

    latest().breakOff()
    await vi.waitFor(() => expect(gets).toBe(1))
    await vi.runAllTimersAsync()
    await vi.waitFor(() => expect(FakeEventSource.instances).toHaveLength(2))
    latest().emit('turn_completed', {})

    await expect(result).resolves.toMatchObject({ status: 'completed' })
    expect(gets).toBe(2)
  })

  test('[TI-07] gives up reconnecting after MAX_RECONNECTS and returns the running turn', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout'] })
    serve('running')
    const result = followTurn('c1', 't1', () => {})

    for (let i = 0; i <= MAX_RECONNECTS; i++) {
      await vi.waitFor(() => expect(FakeEventSource.instances).toHaveLength(i + 1))
      latest().breakOff()
      await vi.waitFor(() => expect(gets).toBe(i + 1))
      await vi.runAllTimersAsync()
    }

    await expect(result).resolves.toMatchObject({ status: 'running' })
  })

  test('[TI-07] an abort closes the stream and rejects', async () => {
    serve('completed')
    const controller = new AbortController()
    const result = followTurn('c1', 't1', () => {}, controller.signal)

    controller.abort()

    await expect(result).rejects.toMatchObject({ name: 'AbortError' })
    expect(latest().closed).toBe(true)
    expect(gets).toBe(0)
  })
})
