import { act, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, test } from 'vitest'
import i18n, { resources } from '../../i18n'
import { DEFAULT_THEME_ID } from '../../themes/default'
import { DICE_EFFECTS, HIGHLIGHT_EFFECTS, TEXT_EFFECTS } from '../effects/effects'
import { fallbackTheme, resolveTheme, themes } from './registry'
import { APP_THEME_STORAGE_KEY, ThemeProvider } from './ThemeProvider'
import { useTheme } from './useTheme'

const [first, second, third] = themes.map((theme) => theme.id)
if (!first || !second || !third) throw new Error('these tests need three registered themes')

afterEach(() => {
  localStorage.clear()
  delete document.documentElement.dataset.theme
})

describe('theme registry', () => {
  test.each(themes.map((theme) => [theme.id, theme] as const))(
    '[NF-15] %s has a valid manifest: id, a name per UI language, known effects',
    (_id, theme) => {
      expect(theme.id).toMatch(/^[a-z][a-z0-9-]{0,39}$/)
      expect(Object.keys(theme.names).sort()).toEqual(Object.keys(resources).sort())
      for (const name of Object.values(theme.names)) expect(name.trim()).not.toBe('')
      expect(TEXT_EFFECTS).toContain(theme.effects.text)
      expect(HIGHLIGHT_EFFECTS).toContain(theme.effects.highlight)
      expect(DICE_EFFECTS).toContain(theme.effects.dice)
      expect(i18n.t(`themes:${theme.id}`, { lng: 'en' })).toBe(theme.names.en)
    },
  )

  test('[NF-15] ids are unique and the app default is registered', () => {
    expect(new Set(themes.map((theme) => theme.id)).size).toBe(themes.length)
    expect(fallbackTheme().id).toBe(DEFAULT_THEME_ID)
  })

  test('[NF-15] campaign override before world profile before app default', () => {
    expect(resolveTheme({ campaignOverride: first, worldTheme: second, appDefault: third }).id).toBe(first)
    expect(resolveTheme({ worldTheme: second, appDefault: third }).id).toBe(second)
    expect(resolveTheme({ appDefault: third }).id).toBe(third)
    expect(resolveTheme({}).id).toBe(DEFAULT_THEME_ID)
  })

  test('[NF-15] unknown or removed ids fall back silently', () => {
    expect(resolveTheme({ campaignOverride: 'gone', worldTheme: second }).id).toBe(second)
    expect(resolveTheme({ campaignOverride: 'gone', worldTheme: 'also-gone', appDefault: 'nope' }).id).toBe(
      DEFAULT_THEME_ID,
    )
  })
})

function Probe() {
  const { theme, setAppTheme } = useTheme()
  return (
    <>
      <output>{theme.id}</output>
      {themes.map((option) => (
        <button key={option.id} type="button" onClick={() => setAppTheme(option.id)}>
          {option.id}
        </button>
      ))}
    </>
  )
}

describe('ThemeProvider', () => {
  test('[NF-15] puts the resolved theme on <html data-theme>', () => {
    render(
      <ThemeProvider worldTheme={second}>
        <Probe />
      </ThemeProvider>,
    )
    expect(document.documentElement.dataset.theme).toBe(second)
  })

  test('[NF-15] switching changes data-theme in place and stores the app default', () => {
    render(
      <ThemeProvider>
        <Probe />
      </ThemeProvider>,
    )
    const html = document.documentElement
    expect(html.dataset.theme).toBe(DEFAULT_THEME_ID)
    const before = screen.getByRole('status')

    act(() => screen.getByRole('button', { name: third }).click())
    expect(html.dataset.theme).toBe(third)
    expect(localStorage.getItem(APP_THEME_STORAGE_KEY)).toBe(third)
    expect(screen.getByRole('status')).toBe(before) // same tree, no remount or reload
  })

  test('[NF-15] a stored unknown app default falls back to the registry default', () => {
    localStorage.setItem(APP_THEME_STORAGE_KEY, 'removed-theme')
    render(
      <ThemeProvider>
        <Probe />
      </ThemeProvider>,
    )
    expect(document.documentElement.dataset.theme).toBe(DEFAULT_THEME_ID)
  })

  test('[NF-15] a campaign override wins over the stored app default', () => {
    localStorage.setItem(APP_THEME_STORAGE_KEY, second)
    render(
      <ThemeProvider campaignOverride={third} worldTheme={first}>
        <Probe />
      </ThemeProvider>,
    )
    expect(document.documentElement.dataset.theme).toBe(third)
  })
})
