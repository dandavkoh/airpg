import { expect, test } from '@playwright/test'

test('[NF-12] the app starts with the empty shell', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('AI RPG')
  await expect(page.locator('html')).toHaveAttribute('lang', 'en')
})
