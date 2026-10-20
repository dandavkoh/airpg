import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, test } from 'vitest'
import { APP_THEME_STORAGE_KEY } from '../../design/theme/ThemeProvider'
import i18n, { LANGUAGE_STORAGE_KEY } from '../../i18n'
import { renderApp } from '../../test/renderApp'

afterEach(async () => {
  localStorage.clear()
  await i18n.changeLanguage('en')
})

describe('SettingsPage', () => {
  test('[NF-12] switching the UI language re-renders at once and is kept', async () => {
    renderApp('/settings')
    const select = await screen.findByRole('combobox', { name: 'Language' })
    expect(screen.getByRole('option', { name: 'Deutsch' })).toBeInTheDocument()
    await userEvent.selectOptions(select, 'de')
    expect(await screen.findByRole('heading', { level: 1, name: 'Einstellungen' })).toBeInTheDocument()
    expect(document.documentElement.lang).toBe('de')
    expect(localStorage.getItem(LANGUAGE_STORAGE_KEY)).toBe('de')
  })

  test('[NF-15] the app default theme is chosen here and kept', async () => {
    renderApp('/settings')
    const select = await screen.findByRole('combobox', { name: 'Theme' })
    const other = [...(select as HTMLSelectElement).options].find((option) => !option.selected)?.value ?? ''
    expect(other).not.toBe('')
    await userEvent.selectOptions(select, other)
    expect(document.documentElement.dataset.theme).toBe(other)
    expect(localStorage.getItem(APP_THEME_STORAGE_KEY)).toBe(other)
  })

  test('[FP-158] the completion sound and the debug details are off by default and kept when switched on', async () => {
    renderApp('/settings')
    const sound = await screen.findByRole('checkbox', { name: 'Play a sound when the narration is done' })
    const debug = screen.getByRole('checkbox', { name: 'Show debug details' })
    expect(sound).not.toBeChecked()
    expect(debug).not.toBeChecked()
    await userEvent.click(sound)
    await userEvent.click(debug)
    expect(sound).toBeChecked()
    expect(localStorage.getItem('completion-sound')).toBe('on')
    expect(localStorage.getItem('debug-details')).toBe('on')
    await userEvent.click(sound)
    expect(localStorage.getItem('completion-sound')).toBeNull()
  })
})
