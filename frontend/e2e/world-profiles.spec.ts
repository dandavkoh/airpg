import { expect, test, type Page } from '@playwright/test'
import { createCampaign, expectFitsAt, WIDTHS } from './helpers'

// S24 against the real backend: world profiles are copied, edited across sections, saved, reloaded and
// moved to the trash; a running campaign shows time and weather and gets a new calendar in GM mode.

const section = (page: Page, name: string) => page.getByRole('tab', { name, exact: true })
const save = (page: Page) => page.getByRole('button', { name: 'Save profile' })

test('[FP-150] [FP-070] a copied world profile is edited, saved, reloaded and moved to the trash', async ({ page }) => {
  test.slow() // several screens, each checked with axe
  await page.goto('/world-profiles')
  await page.getByRole('link', { name: 'Copy Frontier Valley' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'New world profile' })).toBeVisible()
  await page.getByLabel('Name', { exact: true }).fill('Misty Vales')

  await section(page, 'Calendar').click()
  const months = await page.getByLabel(/^Name of month \d+$/).count()
  await page.getByRole('button', { name: 'Add month' }).click()
  await page.getByLabel(`Name of month ${months + 1}`, { exact: true }).fill('Fogmoon')
  await page.getByLabel(`Days in month ${months + 1}`, { exact: true }).fill('20')
  await page.getByLabel('Dusk starts at').fill('19:30')

  await section(page, 'Factions').click()
  await page.getByRole('button', { name: 'Add faction' }).click()
  const factions = await page.getByLabel(/^Name of faction \d+$/).count()
  await page.getByLabel(`Name of faction ${factions}`, { exact: true }).fill('Lantern Order')
  await page.getByRole('group', { name: 'Lantern Order' }).getByRole('button', { name: 'Add reputation tier' }).click()
  await page.getByRole('group', { name: 'Lantern Order' }).getByLabel('Label of tier 1').fill('Trusted')

  await save(page).click()
  await expect(page.getByText('Saved “Misty Vales”.')).toBeVisible()
  await expect(page).toHaveURL(/\/world-profiles\/misty-vales$/)

  await page.reload()
  await expect(page.getByRole('heading', { level: 1, name: 'Edit “Misty Vales”' })).toBeVisible()
  await section(page, 'Calendar').click()
  await expect(page.getByLabel(`Name of month ${months + 1}`, { exact: true })).toHaveValue('Fogmoon')
  await expect(page.getByLabel('Dusk starts at')).toHaveValue('19:30')
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    await expectFitsAt(page, 'world-profile-calendar', width)
  }
  await section(page, 'Factions').click()
  await expect(page.getByRole('group', { name: 'Lantern Order' }).getByLabel('Label of tier 1')).toHaveValue('Trusted')
  await expectFitsAt(page, 'world-profile-factions', 1280)

  await page.getByRole('link', { name: 'All world profiles' }).click()
  await expectFitsAt(page, 'world-profiles', 1280)
  await page.getByRole('button', { name: 'Delete Misty Vales' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Move to trash' }).click()
  await expect(page.getByRole('article', { name: 'Misty Vales' })).toBeHidden()
  await page.reload()
  await expect(page.getByRole('article', { name: 'Frontier Valley' })).toBeVisible()
  await expect(page.getByRole('article', { name: 'Misty Vales' })).toBeHidden()
})

test('[FP-070] [FP-071] the scene shows time and weather; the calendar of a campaign is replaced in GM mode', async ({
  page,
  request,
}) => {
  const id = await createCampaign(request, 'New Calendar')
  await page.goto(`/campaigns/${id}`)
  const time = page.getByRole('complementary', { name: 'Scene' }).getByRole('group', { name: 'Time and weather' })
  await expect(time).toContainText('Season:')
  await expect(time).toContainText(/Year \d/)

  await page.getByRole('navigation', { name: 'Campaign' }).getByRole('link', { name: 'Calendar', exact: true }).click()
  const first = page.getByLabel('Name of month 1', { exact: true })
  await first.fill('Firstmoon')
  await page.getByRole('button', { name: 'Replace the calendar' }).click()
  await expect(page.getByRole('alert')).toContainText('Only in game master mode.')
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    await expectFitsAt(page, 'campaign-calendar', width)
  }

  const url = `/api/v1/campaigns/${id}`
  const rules = (await (await request.get(`${url}/rules`)).json()) as Record<string, unknown>
  expect((await request.put(`${url}/rules`, { data: { ...rules, game_master_mode: true } })).status()).toBe(200)
  await page.getByRole('button', { name: 'Replace the calendar' }).click()
  await expect(page.getByText('The calendar is replaced.')).toBeVisible()
  const stored = (await (await request.get(`${url}/calendar`)).json()) as { calendar: { months: { name: string }[] } }
  expect(stored.calendar.months[0]?.name).toBe('Firstmoon')
})
