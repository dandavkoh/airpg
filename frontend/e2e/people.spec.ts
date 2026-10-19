import { expect, test, type Page } from '@playwright/test'
import { createCampaign, expectFitsAt, WIDTHS } from './helpers'

// S28 against the real backend: someone at the start place joins the party, their sheet opens read-only,
// and the campaign's factions (from the world profile) show standings, take edits and a new faction.

const campaignView = (page: Page, name: string) =>
  page.getByRole('navigation', { name: 'Campaign' }).getByRole('link', { name, exact: true })

test('[FP-142] [FP-041] a companion joins the party and their sheet opens read-only', async ({ page, request }) => {
  const id = await createCampaign(request, 'Good Company')
  const npc = ((await (await request.get(`/api/v1/campaigns/${id}/scene`)).json()) as { present: { name: string }[] }).present[0]
  const name = npc?.name ?? ''
  await page.goto(`/campaigns/${id}`)
  await campaignView(page, 'Party').click()
  await expect(page.getByText('Nobody travels with you.')).toBeVisible()
  await page.getByRole('button', { name: `Invite ${name} to the party` }).click()
  const card = page.getByRole('article', { name })
  await expect(card).toBeVisible()
  await expect(card.getByRole('meter', { name: `Health of ${name}` })).toBeVisible()
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    await expectFitsAt(page, 'party', width)
  }

  await card.getByRole('link', { name: `Character sheet of ${name}` }).click()
  await expect(page.getByRole('heading', { level: 1, name })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Feelings toward you' })).toBeVisible()
  await expect(page.getByRole('button', { name: /^Raise / })).toHaveCount(0)
  await expectFitsAt(page, 'npc-sheet', 1280)

  await campaignView(page, 'Party').click()
  await page.getByRole('button', { name: `Dismiss ${name} from the party` }).click()
  await expect(page.getByText('Nobody travels with you.')).toBeVisible()
})

test('[FP-144] [FP-046] factions show standings, take a new standing and a new faction', async ({ page, request }) => {
  const id = await createCampaign(request, 'Many Banners')
  await page.goto(`/campaigns/${id}/factions`)
  const wardens = page.getByRole('article', { name: 'Valley Wardens' })
  await expect(wardens).toContainText('Your standing:')
  const standing = wardens.getByLabel('Standing with Valley Wardens')
  await standing.fill('35')
  await wardens.getByRole('button', { name: 'Set standing' }).click()
  await expect(wardens).toContainText('Your standing: 35')

  await page.getByRole('button', { name: 'New faction' }).click()
  await page.getByLabel('Name of faction 1', { exact: true }).fill('Ash Circle')
  await page.getByRole('button', { name: 'Create faction' }).click()
  await expect(page.getByRole('article', { name: 'Ash Circle' })).toBeVisible()
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    await expectFitsAt(page, 'factions', width)
  }
  const stored = (await (await request.get(`/api/v1/campaigns/${id}/factions`)).json()) as { name: string }[]
  expect(stored.map((f) => f.name)).toContain('Ash Circle')
})
