import { expect, test, type Page } from '@playwright/test'
import { createCampaign, expectFitsAt, expectNoSeriousAxeViolations, tabTo, WIDTHS } from './helpers'

// S39 against the real backend: after a move there are two visited places; the map draws them with
// Cytoscape and lists them; fast travel goes back with the keyboard alone; a favorite shows under favorites.

const scene = (page: Page) => page.getByRole('complementary', { name: 'Scene' })

test('[FP-146] [FP-065] [FP-148] the map: graph and list, fast travel by keyboard, favorites, world view', async ({ page, request }) => {
  const id = await createCampaign(request, 'Long Roads')
  await page.goto(`/campaigns/${id}`)
  const start = (await scene(page).getByRole('heading', { level: 2 }).first().textContent()) ?? ''
  await scene(page).getByRole('button', { name: /^To / }).first().click()
  await expect(page.getByText(/^You go on to /).last()).toBeVisible()
  const there = (await scene(page).getByRole('heading', { level: 2 }).first().textContent()) ?? ''
  expect(there).not.toBe(start)

  await page.getByRole('navigation', { name: 'Campaign' }).getByRole('link', { name: 'Map', exact: true }).click()
  const list = page.getByRole('list', { name: /^Places in / })
  await expect(list.getByRole('listitem', { name: new RegExp(`^${there}`) })).toContainText('You are here')
  await expect(page.getByTestId('map-graph').locator('canvas').first()).toBeAttached()
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    await expectFitsAt(page, 'map-region', width)
  }

  await list.getByRole('button', { name: `Mark ${start} as favorite` }).click()
  await expect(list.getByRole('listitem', { name: new RegExp(`^${start}`) })).toContainText('Favorite')

  // the list alone, with the keyboard
  const travel = list.getByRole('button', { name: `Travel to ${start}` })
  await tabTo(page, travel, 80)
  await page.keyboard.press('Enter')
  const dialog = page.getByRole('dialog', { name: `Travel to ${start}?` })
  await expect(dialog).toContainText('The journey takes')
  await expectFitsAt(page, 'map-travel', 1280)
  await tabTo(page, dialog.getByRole('button', { name: 'Travel' }))
  await page.keyboard.press('Enter')
  await expect(page).toHaveURL(new RegExp(`/campaigns/${id}$`))
  await expect(scene(page).getByRole('heading', { name: start })).toBeVisible()

  await page.goto(`/campaigns/${id}/map`)
  await page.getByRole('tab', { name: 'Favorites' }).click()
  await expect(page.getByRole('list', { name: 'Favorite places' })).toContainText(start)
  await page.getByRole('tab', { name: 'World' }).click()
  await expect(page.getByRole('list', { name: 'Regions' }).getByText('You are here')).toBeVisible()
  await expectFitsAt(page, 'map-world', 1280)
})

test('[FP-063] [FP-061] [FP-074] a new room by a way, entered and generated; a region within; the game master edits and deletes', async ({ page, request }) => {
  const id = await createCampaign(request, 'Builders')
  await page.goto(`/campaigns/${id}/map`)
  const list = page.getByRole('list', { name: /^Places in / })
  const here = list.getByRole('listitem').filter({ hasText: 'You are here' })
  const start = (await here.locator('span[id]').first().textContent()) ?? ''

  await here.getByRole('button', { name: `Add a way from ${start}` }).click()
  let dialog = page.getByRole('dialog', { name: `A new way from ${start}` })
  await dialog.getByRole('radio', { name: /^A new place here/ }).check()
  await dialog.getByRole('textbox', { name: 'Name' }).fill('Bakery')
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    await expectFitsAt(page, 'map-way', width)
  }
  await dialog.getByRole('button', { name: 'Add a way' }).click()
  await expect(list.getByRole('listitem', { name: /^Bakery/ })).toContainText('Unexplored')

  await here.getByRole('button', { name: `Add a way from ${start}` }).click()
  dialog = page.getByRole('dialog', { name: `A new way from ${start}` })
  await dialog.getByRole('radio', { name: /^A new region within this one/ }).check()
  await dialog.getByRole('textbox', { name: 'Name' }).fill('Golden Inn')
  await dialog.getByRole('button', { name: 'Add a way' }).click()
  await expect(page.getByRole('region', { name: /^Within / })).toContainText('Golden Inn')
  await page.getByRole('tab', { name: 'World' }).click()
  await expect(page.getByRole('list', { name: /^Within / })).toContainText('Golden Inn')

  // entering the room generates it (FP-062), and the way back is there
  await page.goto(`/campaigns/${id}`)
  await scene(page).getByRole('button', { name: /^To Bakery/ }).click()
  await expect(scene(page).getByRole('heading', { level: 2 }).first()).not.toHaveText(start)
  await expect(scene(page).getByRole('button', { name: new RegExp(`^To ${start}`) })).toBeVisible()

  // the game master renames a place; the one the inn hangs off stays, an empty one goes
  const rules = (await (await request.get(`/api/v1/campaigns/${id}/rules`)).json()) as Record<string, unknown>
  expect((await request.put(`/api/v1/campaigns/${id}/rules`, { data: { ...rules, game_master_mode: true } })).status()).toBe(200)
  await page.goto(`/campaigns/${id}/map`)
  await list.getByRole('button', { name: `Edit ${start}` }).click()
  dialog = page.getByRole('dialog', { name: `Edit ${start}` })
  await dialog.getByRole('textbox', { name: 'Name' }).fill('Old Square')
  await dialog.getByRole('button', { name: 'Save' }).click()
  await expect(list.getByRole('listitem', { name: /^Old Square/ })).toBeVisible()
  await list.getByRole('button', { name: 'Delete Old Square' }).click()
  dialog = page.getByRole('dialog', { name: 'Delete Old Square?' })
  await expectNoSeriousAxeViolations(page)
  await dialog.getByRole('button', { name: 'Delete place' }).click()
  await expect(dialog.getByRole('alert')).toHaveText(/^A way into another region starts there/) // the Golden Inn
  await dialog.getByRole('button', { name: 'Cancel' }).click()
  await list.getByRole('button', { name: 'Delete Old Mill' }).click()
  await page.getByRole('dialog', { name: 'Delete Old Mill?' }).getByRole('button', { name: 'Delete place' }).click()
  await expect(list.getByRole('listitem', { name: /^Old Mill/ })).toHaveCount(0)
})
