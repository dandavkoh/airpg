import { expect, test, type APIRequestContext, type Page } from '@playwright/test'
import { createCampaign, expectFitsAt, WIDTHS } from './helpers'

// S37 against the real backend with the fake AI: suggested actions, the complete ability choice with an
// explicit decline, the abilities panel, quest management, and the rules page.

const input = (page: Page) => page.getByRole('textbox', { name: 'Your action' })
const story = (page: Page) => page.getByRole('region', { name: 'Story so far' })
const campaignView = (page: Page, name: string) =>
  page.getByRole('navigation', { name: 'Campaign' }).getByRole('link', { name, exact: true })

async function gameMaster(request: APIRequestContext, id: string, ...tools: Record<string, unknown>[]) {
  const url = `/api/v1/campaigns/${id}`
  const rules = (await (await request.get(`${url}/rules`)).json()) as Record<string, unknown>
  expect((await request.put(`${url}/rules`, { data: { ...rules, game_master_mode: true } })).status()).toBe(200)
  for (const tool of tools) expect((await request.post(`${url}/admin/commands`, { data: tool })).status()).toBe(200)
}

test('[FP-015] a suggested action is chosen and played as the turn', async ({ page, request }) => {
  const id = await createCampaign(request, 'What Now')
  await page.goto(`/campaigns/${id}`)
  await page.getByRole('button', { name: 'Suggest actions' }).click()
  const dialog = page.getByRole('dialog', { name: 'Suggested actions' })
  await expect(dialog.getByRole('button', { name: 'Follow the river road.' })).toBeVisible()
  await expectFitsAt(page, 'suggestions', 1280)
  await dialog.getByRole('button', { name: 'Follow the river road.' }).click()
  await expect(story(page).getByText('Follow the river road.').last()).toBeVisible()
  await expect(page.getByRole('region', { name: /^Roll:/ })).toHaveCount(1)
})

test('[FP-034] the choice opens by itself, one option is declined, the known abilities go into the action', async ({
  page,
  request,
}) => {
  const id = await createCampaign(request, 'Second Level')
  await gameMaster(request, id, { type: 'set_level', level: 2 })
  await page.goto(`/campaigns/${id}`)
  const dialog = page.getByRole('dialog', { name: 'A choice is waiting' })
  await dialog.getByRole('button', { name: 'Create the options' }).click()
  await expect(dialog.getByRole('status')).toContainText('0 of 3 chosen')
  await dialog.getByRole('button', { name: /^Decline Wolf Tongue/ }).click()
  await expect(dialog.getByRole('button', { name: /^Wolf Tongue/ })).toContainText('Declined')
  for (const name of ['Iron Lungs', 'Night Eyes', 'Long Stride']) await dialog.getByRole('button', { name: new RegExp(`^${name}`) }).click()
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    await expectFitsAt(page, 'ability-choice', width)
  }
  await dialog.getByRole('button', { name: 'Learn these abilities' }).click()
  await expect(dialog).toBeHidden()

  await page.getByRole('heading', { level: 1 }).click()
  await page.keyboard.press('a')
  const panel = page.getByRole('dialog', { name: 'Your abilities and spells' })
  await expect(panel.getByRole('heading', { name: 'Passive' })).toBeVisible()
  await panel.getByRole('button', { name: /^Iron Lungs/ }).click()
  await expect(input(page)).toHaveValue(/^\[Iron Lungs \d+\]$/)

  await campaignView(page, 'Character').click()
  await expect(page.getByRole('region', { name: 'Abilities' }).getByRole('heading', { level: 3 }).first()).toBeVisible()
})

test('[FP-143] a quest is paused, an objective is done by hand, and the quest is abandoned', async ({ page, request }) => {
  const id = await createCampaign(request, 'Busy Farm')
  await page.goto(`/campaigns/${id}`)
  await input(page).fill('I ask Hedda for work.')
  await input(page).press('Enter')
  await expect(page.getByRole('region', { name: /^Roll:/ })).toHaveCount(1)
  const offer = page.getByRole('dialog', { name: 'A choice is waiting' }) // opens by itself with the offer
  await offer.getByRole('button', { name: 'Accept' }).click()
  await expect(offer).toBeHidden()
  await campaignView(page, 'Quests').click()
  const quest = page.getByRole('article', { name: /^Lost Lamb/ })
  await quest.getByRole('button', { name: /^Pause Lost Lamb/ }).click()
  await expect(quest.getByText('Paused')).toBeVisible()
  await quest.getByRole('button', { name: 'Mark done: Find the lamb' }).click()
  await expect(quest.getByRole('button', { name: 'Mark done: Find the lamb' })).toBeHidden()
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    await expectFitsAt(page, 'quest-management', width)
  }
  await quest.getByRole('button', { name: /^Abandon Lost Lamb/ }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Abandon quest' }).click()
  await expect(page.getByRole('article', { name: /^Lost Lamb/ })).toBeHidden()
})

test('[FP-151] [FP-025] the rules page saves the rules and the notes for the narrator', async ({ page, request }) => {
  const id = await createCampaign(request, 'House Rules')
  await page.goto(`/campaigns/${id}/rules`)
  const form = page.getByRole('form', { name: 'Rules of this campaign' })
  await form.getByRole('checkbox', { name: 'Game master mode' }).check()
  await form.getByRole('button', { name: 'Save rules' }).click()
  await expect(page.getByText('The rules are saved.')).toBeVisible()
  await page.getByLabel('Notes for the narrator').fill('Keep it cosy.')
  await page.getByRole('button', { name: 'Save notes' }).click()
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    await expectFitsAt(page, 'rules', width)
  }
  await page.reload()
  await expect(form.getByRole('checkbox', { name: 'Game master mode' })).toBeChecked()
  await expect(page.getByLabel('Notes for the narrator')).toHaveValue('Keep it cosy.')
  const rules = (await (await request.get(`/api/v1/campaigns/${id}/rules`)).json()) as { game_master_mode: boolean }
  expect(rules.game_master_mode).toBe(true)
})
