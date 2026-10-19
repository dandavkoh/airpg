import { expect, test, type Page } from '@playwright/test'
import { createCampaign, expectFitsAt, WIDTHS } from './helpers'

// S42 against the real backend: leaving a place, letting two hours pass (game master tool) and coming
// back brings one "while you were away" report; the news page shows it and the last sightings.

const scene = (page: Page) => page.getByRole('complementary', { name: 'Scene' })
const heading = async (page: Page) => (await scene(page).getByRole('heading', { level: 2 }).first().textContent()) ?? ''

test('[NF-14] [FP-028] returning after a while tells what happened; the news page lists it and where people were seen', async ({
  page,
  request,
}) => {
  const id = await createCampaign(request, 'Long Absence')
  const url = `/api/v1/campaigns/${id}`
  const npc = ((await (await request.get(`${url}/scene`)).json()) as { present: { name: string }[] }).present[0]?.name ?? ''
  await page.goto(`/campaigns/${id}`)
  const home = await heading(page)
  await scene(page).getByRole('button', { name: /^To / }).first().click()
  await expect(page.getByText(/^You go on to /).last()).toBeVisible()

  const rules = (await (await request.get(`${url}/rules`)).json()) as Record<string, unknown>
  expect((await request.put(`${url}/rules`, { data: { ...rules, game_master_mode: true } })).status()).toBe(200)
  expect((await request.post(`${url}/admin/commands`, { data: { type: 'advance_time', minutes: 120 } })).status()).toBe(200)
  await page.reload()
  await scene(page).getByRole('button', { name: new RegExp(`^To ${home}`) }).click()
  const report = page.getByRole('region', { name: 'Story so far' }).getByText(new RegExp(`^Back at ${home} after`))
  await expect(report).toBeVisible()

  await page.getByRole('navigation', { name: 'Campaign' }).getByRole('link', { name: 'News', exact: true }).click()
  await expect(page.getByRole('list', { name: 'News' })).toContainText(`Back at ${home} after`)
  await expect(page.getByRole('list', { name: 'Last seen' }).getByRole('listitem', { name: new RegExp(`^${npc}`) })).toContainText('Last seen at')
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    await expectFitsAt(page, 'news', width)
  }
})
