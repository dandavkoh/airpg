import '@testing-library/jest-dom/vitest'
import { cleanup, configure } from '@testing-library/react'
import { afterEach, expect } from 'vitest'
import i18n from '../i18n'

// screens load on demand (App.tsx); the first import of one may take a while on a busy machine
configure({ asyncUtilTimeout: 3000 })

/**
 * Open sets with a deliberate fallback: gear slot ids come from the world (the slot's world label
 * stands in), and an unknown rule code says "not possible" in the UI language (`RefusalError`).
 */
const OPEN_SET = [/^slots\./, /\.refused\./]

// NF-12: a key the UI asks for but no catalog has fails the test that rendered it
const missing: string[] = []
i18n.on('missingKey', (_languages: readonly string[], namespace: string, key: string) => {
  if (!OPEN_SET.some((pattern) => pattern.test(key))) missing.push(`${namespace}:${key}`)
})

afterEach(() => {
  cleanup()
  expect(missing.splice(0), 'i18n keys missing from the catalogs').toEqual([])
})
