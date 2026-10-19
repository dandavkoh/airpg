import { expect, test, type APIRequestContext, type Page } from '@playwright/test'
import { createCampaign, expectFitsAt, expectNoSeriousAxeViolations, tabTo, WIDTHS } from './helpers'

// F5 against the real backend with the fake AI (`tests/e2e_server.py`): every generated place has an
// Iron Helm to pick up, asking "for work" brings a quest offer, and each level gets six ability options.

const input = (page: Page) => page.getByRole('textbox', { name: 'Your action' })
const rollCards = (page: Page) => page.getByRole('region', { name: /^Roll:/ })
const campaignView = (page: Page, name: string) =>
  page.getByRole('navigation', { name: 'Campaign' }).getByRole('link', { name, exact: true })
const choice = (page: Page) => page.getByRole('dialog', { name: 'A choice is waiting' })

async function open(page: Page, campaignId: string) {
  await page.goto(`/campaigns/${campaignId}`)
  await expect(input(page)).toBeVisible()
}

async function play(page: Page, text: string, turn: number) {
  await input(page).fill(text)
  await input(page).press('Enter')
  await expect(rollCards(page)).toHaveCount(turn)
  await expect(page.getByRole('button', { name: 'Cancel turn' })).toBeHidden()
}

/** The game master tool `set_level` (FP-162) needs the GM mode of the campaign rules. */
async function setLevel(request: APIRequestContext, campaignId: string, level: number) {
  const url = `/api/v1/campaigns/${campaignId}`
  const rules = (await (await request.get(`${url}/rules`)).json()) as Record<string, unknown>
  expect((await request.put(`${url}/rules`, { data: { ...rules, game_master_mode: true } })).status()).toBe(200)
  const tool = await request.post(`${url}/admin/commands`, { data: { type: 'set_level', level } })
  expect(tool.status(), await tool.text()).toBe(200)
}

test('[FP-042] [FP-043] [FP-141] a found item is picked up and worn; the sheet fits every width', async ({
  page,
  request,
}) => {
  const id = await createCampaign(request, 'Found Helm')
  await open(page, id)
  const scene = page.getByRole('complementary', { name: 'Scene' })
  await scene.getByRole('button', { name: 'Pick up Iron Helm' }).click()
  await expect(scene.getByText('Iron Helm')).toBeHidden()

  await campaignView(page, 'Character').click()
  await expect(page.getByRole('heading', { name: 'Ash', level: 1 })).toBeVisible()
  await expect(page.getByRole('meter', { name: 'Health' })).toBeVisible()
  await page.getByRole('button', { name: 'Wear Iron Helm' }).click()
  await expect(page.getByText('worn: Head')).toBeVisible()
  await expect(page.getByRole('region', { name: 'Worn' })).toContainText('Iron Helm')

  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    await expectFitsAt(page, 'character', width)
  }
  // and off again with the keyboard alone
  const takeOff = page.getByRole('button', { name: 'Take off Iron Helm' })
  await tabTo(page, takeOff, 80)
  await page.keyboard.press('Enter')
  await expect(page.getByRole('button', { name: 'Wear Iron Helm' })).toBeVisible()
})

test('[FP-090] [FP-020] [FP-143] a quest offer blocks the next turn until it is accepted', async ({
  page,
  request,
}) => {
  const id = await createCampaign(request, 'Lost Lamb')
  await open(page, id)
  await play(page, 'I ask Hedda for work.', 1)

  await input(page).fill('I look around.')
  await input(page).press('Enter')
  const dialog = choice(page)
  await expect(dialog).toContainText('Answer the quest offers before you go on.')
  await expect(dialog).toContainText('Find the lamb')
  await expectNoSeriousAxeViolations(page)
  await dialog.getByRole('button', { name: 'Accept' }).click()
  await expect(dialog).toBeHidden()

  await campaignView(page, 'Quests').click()
  const open_ = page.getByRole('region', { name: 'Open quests' })
  await expect(open_).toContainText('Lost Lamb')
  await expect(open_.getByRole('list', { name: 'Objectives' }).getByRole('listitem')).toHaveCount(2)
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    await expectFitsAt(page, 'quests', width)
  }
})

test('[FP-034] [FP-020] after a level-up the abilities are chosen in the UI, then turns work again', async ({
  page,
  request,
}) => {
  const id = await createCampaign(request, 'Level Up')
  await setLevel(request, id, 3) // two levels wait for their abilities
  await page.goto(`/campaigns/${id}`)

  // S37: a pending choice opens by itself when the campaign loads
  const dialog = choice(page)
  await expect(dialog).toContainText('Choose your new abilities before you go on.')
  await dialog.getByRole('button', { name: 'Create the options' }).click()
  await expect(dialog.getByRole('heading', { name: 'Level 2' })).toBeVisible()
  await expect(dialog.locator('[aria-pressed="false"]')).toHaveCount(6)
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    await expectFitsAt(page, 'abilities', width)
  }
  for (const name of ['Iron Lungs', 'Night Eyes', 'Steady Hands']) {
    await dialog.getByRole('button', { name: new RegExp(`^${name}`) }).click()
  }
  await dialog.getByRole('button', { name: 'Learn these abilities' }).click()

  // the second level with the keyboard alone
  const create = dialog.getByRole('button', { name: 'Create the options' })
  await expect(create).toBeVisible()
  await tabTo(page, create)
  await page.keyboard.press('Enter')
  await expect(dialog.getByRole('heading', { name: 'Level 3' })).toBeVisible()
  for (const name of ['Wolf Tongue', 'Long Stride', 'Calm Mind']) {
    await tabTo(page, dialog.getByRole('button', { name: new RegExp(`^${name}`) }))
    await page.keyboard.press('Space')
  }
  await tabTo(page, dialog.getByRole('button', { name: 'Learn these abilities' }))
  await page.keyboard.press('Enter')
  await expect(dialog).toBeHidden()

  await play(page, 'I look around.', 1)
  await campaignView(page, 'Character').click()
  const abilities = page.getByRole('region', { name: 'Abilities' })
  await expect(abilities).toContainText('Iron Lungs')
  await expect(abilities).toContainText('Calm Mind')
  await expect(page.getByText(/waits for its abilities/)).toBeHidden()
})

test('[FP-039] [FP-080] the adventure shows the needs; carried things show their rolled rarity', async ({ page, request }) => {
  const id = await createCampaign(request, 'Rare Finds')
  await page.goto(`/campaigns/${id}`)
  const needs = page.getByRole('complementary', { name: 'Scene' }).getByRole('region', { name: 'Your needs' })
  await expect(needs.getByRole('meter')).toHaveCount(4)
  await expect(needs.getByRole('meter', { name: 'Mana' })).toBeVisible()
  await page.goto(`/campaigns/${id}/character`)
  const staff = page.getByRole('group', { name: 'Walking Staff (1)' })
  await expect(staff).toContainText(/Junk|Common|Uncommon|Rare|Epic|Legendary|Artifact/)
  await expectNoSeriousAxeViolations(page)

  // FP-157: the details of an item, with every value the backend knows
  await staff.getByRole('button', { name: 'Walking Staff', exact: true }).click()
  const details = page.getByRole('dialog', { name: 'Walking Staff' })
  await expect(details.getByLabel('Values')).toContainText('Typeweapon')
  await expect(details.getByLabel('Values')).toContainText('Weight1.5 kg')
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    await expectFitsAt(page, 'item-details', width)
  }
  await details.getByRole('button', { name: 'Close' }).click()
  await expect(details).toBeHidden()
})

test('[FP-053] a deadline is added in the scene and counts down there', async ({ page, request }) => {
  const id = await createCampaign(request, 'Against the Clock')
  await page.goto(`/campaigns/${id}`)
  const trackers = page.getByRole('complementary', { name: 'Scene' }).getByRole('region', { name: 'Trackers' })
  await expect(trackers).toContainText('Nothing is being tracked.')
  await trackers.getByRole('button', { name: 'Add tracker' }).click()
  const dialog = page.getByRole('dialog', { name: 'A new tracker' })
  await dialog.getByRole('textbox', { name: 'Name' }).fill('Save Mira')
  await expectNoSeriousAxeViolations(page)
  await dialog.getByRole('button', { name: 'Add tracker' }).click()
  await expect(trackers).toContainText('Save Mira')
  await expect(trackers).toContainText('3 days left')
  await trackers.getByRole('button', { name: 'Remove tracker Save Mira' }).click()
  await expect(trackers).toContainText('Nothing is being tracked.')
})
