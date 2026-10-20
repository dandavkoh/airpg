import { expect, test } from '@playwright/test'
import { createCampaign, expectNoSeriousAxeViolations, tabTo, WIDTHS } from './helpers'

test('[FP-152] without a provider the banner says so and diagnostics show the backend', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('status').filter({ hasText: 'The AI is not configured' })).toBeVisible()
  await tabTo(page, page.getByRole('link', { name: 'Show diagnostics' }))
  await page.keyboard.press('Enter')
  const backend = page.getByRole('region', { name: 'Backend' })
  await expect(backend).toContainText('Writable')
  await expect(page.getByRole('region', { name: 'AI' })).toContainText('Not configured')
})

test('[NF-12] the UI language is switched in the settings and kept over a reload', async ({ page }) => {
  await page.goto('/settings')
  await page.getByRole('combobox', { name: 'Language' }).selectOption('de')
  await expect(page.getByRole('heading', { level: 1, name: 'Einstellungen' })).toBeVisible()
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('lang', 'de')
  await page.getByRole('combobox', { name: 'Sprache' }).selectOption('en')
  await expect(page.getByRole('heading', { level: 1, name: 'Settings' })).toBeVisible()
})

test('[NF-15] the app default theme from the settings applies to the campaign list', async ({ page }) => {
  await page.goto('/settings')
  const select = page.getByRole('combobox', { name: 'Theme' })
  const other = await select.locator('option:not(:checked)').first().getAttribute('value')
  expect(other).toBeTruthy()
  await select.selectOption(other ?? '')
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Campaigns' }).click()
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('data-theme', other ?? '')
})

test('[NF-06] every route passes axe and fits 375, 768 and 1280 px', async ({ page, request }) => {
  test.slow() // 16 axe runs; the campaign list grows with the suite
  const id = await createCampaign(request, 'Axe Hollow')
  const routes = { campaigns: '/', snapshots: `/campaigns/${id}/snapshots`, settings: '/settings', diagnostics: '/diagnostics', 'not-found': '/nowhere' }
  for (const [name, path] of Object.entries(routes)) {
    for (const width of WIDTHS) {
      await page.setViewportSize({ width, height: 900 })
      await page.goto(path)
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
      await expect(page.getByText('Loading…')).toHaveCount(0)
      await expectNoSeriousAxeViolations(page)
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
      expect(overflow, `${name} at ${width}px`).toBeLessThanOrEqual(0)
      await page.screenshot({ path: `test-results/screens/${name}-${width}.png`, fullPage: true })
    }
  }
  // open dialogs too
  await page.goto('/')
  await page.getByRole('button', { name: 'Delete Axe Hollow' }).click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await expectNoSeriousAxeViolations(page)
})
