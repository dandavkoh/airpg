import { vi } from 'vitest'

/** Stand-in for the browser EventSource (jsdom has none); a test drives it by hand. */
export class FakeEventSource extends EventTarget {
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
  /** The connection drops, as `onerror` reports it. */
  breakOff() {
    this.onerror?.()
  }
  close() {
    this.closed = true
  }
}

/** Installs the fake for one test file; call in `beforeEach`. */
export function installFakeEventSource() {
  FakeEventSource.instances = []
  vi.stubGlobal('EventSource', FakeEventSource)
}

/** The stream opened last. */
export function latestStream(): FakeEventSource {
  const source = FakeEventSource.instances.at(-1)
  if (!source) throw new Error('no stream open')
  return source
}
