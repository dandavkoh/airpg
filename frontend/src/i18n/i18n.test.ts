import { afterEach, describe, expect, test, vi } from 'vitest'
import { detectLanguage, LANGUAGE_STORAGE_KEY, resources } from '.'

/** Every key path of a catalog, e.g. "errors.not_found". */
function keys(value: unknown, prefix = ''): string[] {
  if (typeof value !== 'object' || value === null) return [prefix]
  return Object.entries(value).flatMap(([k, v]) => keys(v, prefix ? `${prefix}.${k}` : k))
}

describe('i18n', () => {
  afterEach(() => {
    localStorage.clear()
    vi.unstubAllGlobals()
  })

  test('[NF-12] de and en catalogs have the same keys', () => {
    for (const namespace of Object.keys(resources.en) as (keyof typeof resources.en)[]) {
      expect(keys(resources.de[namespace]).sort()).toEqual(keys(resources.en[namespace]).sort())
    }
  })

  test('[NF-12] every backend error code has a message', async () => {
    const { default: openapi } = await import('../../../backend/openapi.json')
    const codes: string[] = openapi.components.schemas.ErrorCode.enum
    const known = Object.keys(resources.en.common.errors)
    // Framework-level codes the UI never shows by code (it falls back to the backend title).
    const fallback = ['method_not_allowed', 'origin_not_allowed', 'http_error', 'game_master_mode_required', 'upload_too_large', 'unsupported_media', 'images_disabled', 'payload_too_large']
    expect(codes.filter((c) => !known.includes(c) && !fallback.includes(c))).toEqual([])
  })

  test('[NF-12] the stored preference wins over the browser language', () => {
    vi.stubGlobal('navigator', { language: 'en-US' })
    localStorage.setItem(LANGUAGE_STORAGE_KEY, 'de')
    expect(detectLanguage()).toBe('de')
  })

  test('[NF-12] the browser language is used when supported, else English', () => {
    vi.stubGlobal('navigator', { language: 'de-AT' })
    expect(detectLanguage()).toBe('de')
    vi.stubGlobal('navigator', { language: 'fr-FR' })
    expect(detectLanguage()).toBe('en')
    localStorage.setItem(LANGUAGE_STORAGE_KEY, 'xx')
    expect(detectLanguage()).toBe('en')
  })
})
