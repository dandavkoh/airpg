import { afterEach, describe, expect, test, vi } from 'vitest'
import { randomId } from './ids'

describe('randomId', () => {
  afterEach(() => vi.unstubAllGlobals())

  test('returns a UUID v4 without crypto.randomUUID (plain HTTP on a LAN address)', () => {
    const real = globalThis.crypto
    vi.stubGlobal('crypto', { getRandomValues: (array: Uint8Array) => real.getRandomValues(array) })
    expect(randomId()).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/)
  })
})
