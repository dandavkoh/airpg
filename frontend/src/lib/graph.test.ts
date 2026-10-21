import { describe, expect, test } from 'vitest'
import { onePerPair } from './graph'

describe('onePerPair', () => {
  test('[FP-066] a way and its way back are one line; a lone direction stays', () => {
    const edges = [
      { id: 'to-mill', source: 'green', target: 'mill' },
      { id: 'to-green', source: 'mill', target: 'green' },
      { id: 'to-dock', source: 'green', target: 'dock' },
    ]
    expect(onePerPair(edges).map((e) => e.id)).toEqual(['to-mill', 'to-dock'])
  })
})
