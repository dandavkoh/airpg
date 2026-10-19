import { expect, test, type APIRequestContext, type Page } from '@playwright/test'
import { createCampaign, expectFitsAt, WIDTHS } from './helpers'

// S33 against the real backend with the fake AI: studying a scroll teaches "Spark", "I cast" casts it;
// a game master tool gives mana, a modular rifle with a module and an implant to try the workbench and
// the implant slots.

const input = (page: Page) => page.getByRole('textbox', { name: 'Your action' })

async function gameMaster(request: APIRequestContext, id: string, ...tools: Record<string, unknown>[]) {
  const url = `/api/v1/campaigns/${id}`
  const rules = (await (await request.get(`${url}/rules`)).json()) as Record<string, unknown>
  expect((await request.put(`${url}/rules`, { data: { ...rules, game_master_mode: true } })).status()).toBe(200)
  for (const tool of tools) {
    const response = await request.post(`${url}/admin/commands`, { data: tool })
    expect(response.status(), await response.text()).toBe(200)
  }
}

test('[FP-182] a learned spell is cast from the spell list as an action and spends mana', async ({ page, request }) => {
  const id = await createCampaign(request, 'Spark of Hope')
  await page.goto(`/campaigns/${id}`)
  await input(page).fill('I study the scroll.')
  await input(page).press('Enter')
  await expect(page.getByRole('region', { name: 'Story so far' }).getByText('You read the scroll; the word for spark settles in.').last()).toBeVisible() // live and finished entry may coexist briefly
  await expect(page.getByRole('button', { name: 'Cancel turn' })).toBeHidden()

  await page.getByRole('navigation', { name: 'Campaign' }).getByRole('link', { name: 'Character', exact: true }).click()
  const spark = page.getByRole('region', { name: 'Spells' }).getByRole('listitem', { name: 'Spark' })
  await expect(spark).toContainText('costs 10 mana')
  await gameMaster(request, id, { type: 'set_need', bar_id: 'mana', value: 50 })
  await page.reload()
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    await expectFitsAt(page, 'spells', width)
  }
  await page.getByRole('button', { name: 'Cast Spark' }).click()
  await expect(input(page)).toHaveValue('I cast Spark.')
  await input(page).press('Enter')
  await expect(page.getByRole('region', { name: 'Story so far' }).getByText('You cast Spark (10 mana).')).toBeVisible()
})

test('[FP-180] a module goes into a free slot at the workbench and comes out again', async ({ page, request }) => {
  const id = await createCampaign(request, 'Gunsmith')
  const rifle = { id: 'old-rifle', name: 'Old Rifle', kind: 'item', gear_slot: 'hands', module_slots: [{ type: 'module' }, { type: 'module' }] }
  const scope = { id: 'brass-scope', name: 'Brass Scope', kind: 'item', module_type: 'module' }
  await gameMaster(request, id, { type: 'import_item', thing: rifle }, { type: 'import_item', thing: scope })
  await page.goto(`/campaigns/${id}/character`)
  await page.getByRole('group', { name: 'Old Rifle (1)' }).getByRole('button', { name: 'Modules (0/2)' }).click()
  const dialog = page.getByRole('dialog', { name: 'Modules of Old Rifle' })
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    await expectFitsAt(page, 'workbench', width)
  }
  await dialog.getByRole('button', { name: 'Install Brass Scope' }).click()
  await expect(dialog.getByRole('list', { name: 'Slots' })).toContainText('Brass Scope')
  await dialog.getByRole('button', { name: 'Remove Brass Scope' }).click()
  await expect(dialog.getByRole('button', { name: 'Install Brass Scope' })).toBeVisible()
  await dialog.getByRole('button', { name: 'Install Brass Scope' }).click()
  await dialog.getByRole('button', { name: 'Close' }).click()
  await expect(page.getByRole('group', { name: 'Old Rifle (1)' })).toContainText('Modules: Brass Scope')
  await expect(page.getByRole('group', { name: 'Brass Scope (1)' })).toHaveCount(0)
})

test('[FP-181] an implant goes into its body slot and comes out again', async ({ page, request }) => {
  const id = await createCampaign(request, 'Chrome Heart')
  const arm = { id: 'servo-arm', name: 'Servo Arm', kind: 'item', implant_slot: 'arm' }
  await gameMaster(request, id, { type: 'import_item', thing: arm })
  await page.goto(`/campaigns/${id}/character`)
  const implants = page.getByRole('region', { name: 'Implants' })
  await implants.getByRole('button', { name: 'Implant Servo Arm' }).click()
  await expect(implants.getByText('arm: 1 of 1')).toBeVisible()
  await expectFitsAt(page, 'implants', 1280)
  await implants.getByRole('button', { name: 'Remove implant Servo Arm' }).click()
  await expect(implants.getByRole('button', { name: 'Implant Servo Arm' })).toBeVisible()
})
