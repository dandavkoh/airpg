import { expect, test, type APIRequestContext, type Page } from '@playwright/test'
import { createCampaign, expectFitsAt, WIDTHS } from './helpers'

// S31 against the real backend with the fake AI (`tests/e2e_server.py`): crafting makes a whistle from
// nothing, the first trade with anyone buys the start kit's bread and sells a honey jar, and a satchel
// (given by a game master tool) is a container to put things in and take them out.

const scene = (page: Page) => page.getByRole('complementary', { name: 'Scene' })

async function firstNpc(request: APIRequestContext, id: string) {
  const body = (await (await request.get(`/api/v1/campaigns/${id}/scene`)).json()) as { present: { name: string }[] }
  return body.present[0]?.name ?? ''
}

test('[FP-083] [FP-155] something is crafted from the scene and lands in the inventory', async ({ page, request }) => {
  const id = await createCampaign(request, 'Busy Hands')
  await page.goto(`/campaigns/${id}`)
  await scene(page).getByRole('button', { name: 'Craft something' }).click()
  const dialog = page.getByRole('dialog', { name: 'Crafting' })
  await dialog.getByLabel('What do you want to make?').fill('Whistle')
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    await expectFitsAt(page, 'crafting', width)
  }
  await dialog.getByRole('button', { name: 'Make it' }).click()
  const result = dialog.getByRole('region', { name: 'Result' })
  await expect(result).toContainText('You carve a small whistle.')
  await expect(result).toContainText(/Made: Twig Whistle \d+/)
  await dialog.getByRole('button', { name: 'Close' }).click()
  await page.getByRole('navigation', { name: 'Campaign' }).getByRole('link', { name: 'Character', exact: true }).click()
  await expect(page.getByRole('region', { name: 'Carried' })).toContainText(/Twig Whistle \d+/)
})

test('[FP-084] [FP-155] a trade: prices from the backend, quantities chosen, the settlement shown', async ({ page, request }) => {
  const id = await createCampaign(request, 'Market Day')
  const merchant = await firstNpc(request, id)
  await page.goto(`/campaigns/${id}`)
  await scene(page).getByRole('button', { name: `Trade with ${merchant}` }).click()
  const dialog = page.getByRole('dialog', { name: `Trade with ${merchant}` })
  const mine = dialog.getByRole('region', { name: 'You sell' })
  const theirs = dialog.getByRole('region', { name: `${merchant} sells` })
  await expect(mine).toContainText('Bread Loaf')
  await expect(mine).toContainText('2 each')
  await expect(theirs).toContainText('3 each')
  await mine.getByLabel('How many Bread Loaf').fill('1')
  await theirs.getByLabel(/^How many Honey Jar/).fill('1')
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    await expectFitsAt(page, 'trade', width)
  }
  await dialog.getByRole('button', { name: 'Trade', exact: true }).click()
  await expect(dialog.getByText('Trade done.')).toBeVisible()
  await expect(dialog.getByText('You pay 1.')).toBeVisible()
  await dialog.getByRole('button', { name: 'Leave' }).click()
  await expect(dialog).toBeHidden()
})

test('[FP-082] [FP-081] a carried container takes things and gives them back; a stack is dropped', async ({ page, request }) => {
  const id = await createCampaign(request, 'Deep Pockets')
  const url = `/api/v1/campaigns/${id}`
  const rules = (await (await request.get(`${url}/rules`)).json()) as Record<string, unknown>
  expect((await request.put(`${url}/rules`, { data: { ...rules, game_master_mode: true } })).status()).toBe(200)
  const satchel = { id: 'satchel', name: 'Satchel', kind: 'item', is_container: true, description: 'Worn leather.' }
  const imported = await request.post(`${url}/admin/commands`, { data: { type: 'import_item', thing: satchel } })
  expect(imported.status(), await imported.text()).toBe(200)

  await page.goto(`/campaigns/${id}/character`)
  const bag = page.getByRole('group', { name: 'Satchel (1)' })
  await bag.getByRole('button', { name: 'Open' }).click()
  const dialog = page.getByRole('dialog', { name: 'Satchel' })
  await expect(dialog.getByText('It is empty.')).toBeVisible()
  await dialog.getByRole('region', { name: 'You carry' }).getByRole('button', { name: 'Store Bread Loaf' }).click()
  const inside = dialog.getByRole('region', { name: 'Inside Satchel' })
  await expect(inside).toContainText('Bread Loaf')
  await expectFitsAt(page, 'container', 1280)
  await inside.getByRole('button', { name: 'Take Bread Loaf' }).click()
  await expect(dialog.getByText('It is empty.')).toBeVisible()
  await dialog.getByRole('button', { name: 'Close' }).click()

  const bread = page.getByRole('group', { name: /^Bread Loaf/ })
  await bread.getByRole('button', { name: 'Drop' }).click()
  await expect(page.getByRole('group', { name: /^Bread Loaf/ })).toHaveCount(0)
  const things = ((await (await request.get(`${url}/scene`)).json()) as { things: { thing: { name: string } }[] }).things
  expect(things.map((t) => t.thing.name)).toContain('Bread Loaf')
})
