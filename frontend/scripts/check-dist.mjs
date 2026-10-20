// Fails the build when the bundle carries anything secret-shaped (frontend/AGENTS.md §11) or the
// test-only API mocks (MSW, §6: no mock data in product code).
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'

export const FORBIDDEN = [
  /OPENROUTER/i,
  /sk-or-/,
  /api_key/i,
  /AI_PROVIDERS/,
  /suite-canary/, // backend test canary (backend/tests/conftest.py)
  /\[MSW\]/, // MSW's log prefix survives minification
  /mockServiceWorker/,
]

/** @param {string} dir @returns {string[]} one line per hit: "<file>: <pattern>" */
export function findLeaks(dir) {
  return readdirSync(dir, { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile())
    .flatMap((entry) => {
      const file = join(entry.parentPath, entry.name)
      const text = readFileSync(file, 'latin1')
      return FORBIDDEN.filter((pattern) => pattern.test(text)).map((pattern) => `${file}: ${pattern}`)
    })
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) {
  const leaks = findLeaks(process.argv[2] ?? 'dist')
  if (leaks.length > 0) {
    console.error(`dist/ contains secret-shaped values or mocks:\n${leaks.join('\n')}`)
    process.exit(1)
  }
  console.log('check-dist: no secret-shaped values and no mocks in the bundle')
}
