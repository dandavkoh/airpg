import { mkdirSync, mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { describe, expect, test } from 'vitest'
import { findLeaks } from './check-dist.mjs'

describe('check-dist', () => {
  test('[TI-07] finds secret-shaped values in nested bundle files', () => {
    const dir = mkdtempSync(join(tmpdir(), 'dist-'))
    mkdirSync(join(dir, 'assets'))
    writeFileSync(join(dir, 'index.html'), '<html></html>')
    writeFileSync(join(dir, 'assets', 'a.js'), 'const k="sk-or-v1-suite-canary-5f2e9a71c3d84b06";const e="OPENROUTER_KEY"')

    const leaks = findLeaks(dir)

    expect(leaks).toHaveLength(3)
    expect(leaks.every((line) => line.includes('a.js'))).toBe(true)
  })

  test('[TI-07] finds MSW in the bundle', () => {
    const dir = mkdtempSync(join(tmpdir(), 'dist-'))
    writeFileSync(join(dir, 'a.js'), 'console.warn("[MSW] Mocking enabled.");navigator.serviceWorker.register("/mockServiceWorker.js")')
    expect(findLeaks(dir)).toHaveLength(2)
  })

  test('[TI-07] a clean bundle passes', () => {
    const dir = mkdtempSync(join(tmpdir(), 'dist-'))
    writeFileSync(join(dir, 'index.js'), 'console.log("hello")')
    expect(findLeaks(dir)).toEqual([])
  })
})
