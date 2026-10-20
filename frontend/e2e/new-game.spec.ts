import { expect, test, type Page } from '@playwright/test'
import { expectFitsAt, tabTo, WIDTHS } from './helpers'

// Rebuild of legacy `tests/e2e/new-game.smoke.spec.js` against the real backend with the fake AI:
// the form renders its core controls, the start date follows the calendar's month lengths, and a
// submitted game leads on to the started adventure (legacy: the adventure tab).

const next = (page: Page) => page.getByRole('button', { name: 'Next' }).click()

test('[FP-149] a complete new game through the form, listed after a reload', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('link', { name: 'New game' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'New game' })).toBeVisible()

  // world: shipped profile, its theme as preview, campaign name, narration language
  await expect(page.getByRole('radio', { name: /Frontier Valley/ })).toBeChecked()
  const preview = page.getByTestId('theme-preview')
  const valleyTheme = await preview.getAttribute('data-theme')
  await page.getByRole('radio', { name: /Salvage Station/ }).check()
  await expect(preview).not.toHaveAttribute('data-theme', valleyTheme ?? '')
  await page.getByRole('radio', { name: /Frontier Valley/ }).check()
  await expect(preview).toHaveAttribute('data-theme', valleyTheme ?? '')
  await page.getByLabel('Campaign name').fill('Form Hollow')
  await expect(page.getByLabel('Narration language')).toHaveValue('en')
  await next(page)

  // character: the profile's template, refined
  await expect(page.getByLabel('Character name')).toHaveValue('Ash')
  await page.getByLabel('Character name').fill('Wren')
  await next(page)

  // points: pools and bounds from the backend
  const attributes = page.getByRole('meter', { name: 'Attribute points' })
  const before = await attributes.getAttribute('aria-valuenow')
  await page.getByRole('button', { name: 'Raise Strength' }).click()
  await expect(attributes).toHaveAttribute('aria-valuenow', String(Number(before) - 1))
  await next(page)

  // summary and start
  await expect(page.getByRole('heading', { name: 'Summary' })).toBeVisible()
  await expect(page.getByText('Strength 11')).toBeVisible()
  await page.getByRole('button', { name: 'Start adventure' }).click()
  // the adventure opens with the intro (FP-027) in the campaign language
  await expect(page).toHaveURL(/\/campaigns\/[a-z0-9-]+$/)
  await expect(page.getByRole('heading', { level: 1, name: 'Form Hollow' })).toBeVisible()
  await expect(page.locator('p[lang="en"]').first()).not.toBeEmpty()

  await page.getByRole('link', { name: 'Campaigns' }).click()
  await page.reload()
  await expect(page.getByRole('article', { name: 'Form Hollow' })).toBeVisible()
})

test('[FP-048] a world profile is saved with theme and start date and can be chosen again', async ({ page }) => {
  await page.goto('/new')
  await page.getByLabel('Campaign name').fill('Profile Ford')
  await next(page)
  await next(page)
  await expect(page.getByRole('meter', { name: 'Attribute points' })).toBeVisible()
  await next(page)
  await page.getByRole('button', { name: 'Save as world profile' }).click()
  const dialog = page.getByRole('dialog', { name: 'Save as world profile' })
  await dialog.getByLabel('Profile name').fill('Quiet Ford')
  const theme = dialog.getByRole('combobox', { name: 'Theme' })
  const chosen = await theme.locator('option[value]:not([value=""]):not(:checked)').last().getAttribute('value')
  await theme.selectOption(chosen ?? '')
  await expect(dialog.getByTestId('theme-preview')).toHaveAttribute('data-theme', chosen ?? '')
  // the day list follows the month's length (legacy smoke: `#startDay` options = month days)
  await dialog.getByLabel('Month').selectOption('February')
  await expect(dialog.getByLabel('Day').locator('option')).toHaveCount(28)
  await dialog.getByLabel('Day').selectOption('2')
  await dialog.getByRole('button', { name: 'Save profile' }).click()
  await expect(page.getByText('“Quiet Ford” saved as world profile.')).toBeVisible()
  await expect(page.getByText(/^Quiet Ford/)).toBeVisible()
  await expect(page.getByText(/Starts on 2 February/)).toBeVisible()

  // loading = choosing it in a fresh form
  await page.goto('/new')
  const own = page.getByRole('radio', { name: /Quiet Ford/ })
  await expect(page.getByRole('radiogroup').or(page.getByRole('group', { name: 'World profile' }))).toContainText('Own')
  await own.check()
  await expect(page.getByTestId('theme-preview')).toHaveAttribute('data-theme', chosen ?? '')
  await expect(page.getByText(/Starts on 2 February/)).toBeVisible()
})

test('[FP-149] the form works with the keyboard alone', async ({ page }) => {
  await page.goto('/new')
  await tabTo(page, page.getByLabel('Campaign name'))
  await page.keyboard.type('Key Vale')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('heading', { name: 'Character' })).toBeFocused()
  await tabTo(page, page.getByRole('button', { name: 'Next' }))
  await page.keyboard.press('Enter')
  await expect(page.getByRole('heading', { name: 'Points' })).toBeFocused()
  const raise = page.getByRole('button', { name: 'Raise Dexterity' })
  await tabTo(page, raise)
  await page.keyboard.press('Enter')
  await expect(raise).toBeFocused() // the focus stays while the backend checks
  await tabTo(page, page.getByRole('button', { name: 'Next' }), 80) // past 28 rows of − and +
  await page.keyboard.press('Enter')
  await expect(page.getByRole('heading', { name: 'Summary' })).toBeFocused()
  await expect(page.getByText(/Dexterity 11/)).toBeVisible() // no points are pre-spent, it starts at 10
})

test('[FP-149] every step passes axe and fits 375, 768 and 1280 px', async ({ page }) => {
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    await page.goto('/new')
    await expect(page.getByTestId('theme-preview')).toBeVisible()
    await expectFitsAt(page, 'new-game-world', width)
    await page.getByLabel('Campaign name').fill('Fit Glen')
    await next(page)
    await expect(page.getByLabel('Character name')).toBeVisible()
    await expectFitsAt(page, 'new-game-character', width)
    await next(page)
    await expect(page.getByRole('button', { name: 'Raise Dexterity' })).toBeVisible()
    await expectFitsAt(page, 'new-game-points', width)
    await next(page)
    await expect(page.getByRole('heading', { name: 'Summary' })).toBeVisible()
    await expectFitsAt(page, 'new-game-summary', width)
    await page.getByRole('button', { name: 'Save as world profile' }).click()
    await expect(page.getByRole('dialog')).toBeVisible()
    await expectFitsAt(page, 'new-game-save-profile', width)
  }
})
