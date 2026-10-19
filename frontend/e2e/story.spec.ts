import { expect, test } from '@playwright/test'
import { createCampaign, expectFitsAt, WIDTHS } from './helpers'

// S47/S48 against the real backend: story tools with search and export, lorebooks imported from a
// SillyTavern file, the relationship graph with its list, the statistics page and entity tooltips.

const LOREBOOK = { entries: { 0: { uid: 0, key: ['mill'], content: 'The mill was built by the first settlers.', comment: '', constant: false } } }

test('[FP-147] [FP-166] [FP-157] story tools: the story searched, the export downloaded, tooltips on names', async ({ page, request }) => {
  const id = await createCampaign(request, 'Told Tales')
  await page.goto(`/campaigns/${id}`)
  const npc = page.getByRole('complementary', { name: 'Scene' }).getByRole('link', { name: /^Character sheet of / }).first()
  await npc.hover()
  await expect(page.getByRole('tooltip').first()).toContainText('Level')

  await page.getByRole('navigation', { name: 'Campaign' }).getByRole('link', { name: 'Story tools' }).click()
  const entries = page.getByRole('list', { name: 'Story entries' })
  await expect(entries.getByRole('listitem').first()).toBeVisible()
  await page.getByRole('searchbox', { name: 'Search the story' }).fill('zzz-nothing')
  await page.keyboard.press('Enter')
  await expect(page.getByText('No entries match.')).toBeVisible()
  await page.getByRole('tab', { name: 'Scene summaries' }).click()
  await expect(page.getByText('No scene summaries yet')).toBeVisible()

  const download = page.waitForEvent('download')
  await page.getByRole('link', { name: 'Download as Markdown' }).click()
  expect((await download).suggestedFilename()).toBe(`${id}.md`)
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    await expectFitsAt(page, 'story-tools', width)
  }
})

test('[FP-154] a lorebook is imported, read and switched off', async ({ page, request }) => {
  const id = await createCampaign(request, 'Lore Keepers')
  await page.goto(`/campaigns/${id}/lorebooks`)
  await expect(page.getByText('No lorebooks yet')).toBeVisible()
  await page.getByLabel('Lorebook file').setInputFiles({ name: 'Valley Lore.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(LOREBOOK)) })
  await expect(page.getByText('Valley Lore imported with 1 entry.')).toBeVisible()
  const book = page.getByRole('list', { name: 'Lorebooks' }).getByRole('listitem', { name: 'Valley Lore' })
  await book.getByRole('button', { name: 'Entries of Valley Lore' }).click()
  await expect(page.getByRole('dialog', { name: 'Valley Lore' })).toContainText('The mill was built by the first settlers.')
  await page.keyboard.press('Escape')
  await book.getByRole('checkbox', { name: 'Use Valley Lore' }).click() // the backend's answer switches it
  await expect(book).toContainText('Off')
  await page.getByLabel('Lorebook file').setInputFiles({ name: 'broken.json', mimeType: 'application/json', buffer: Buffer.from('{oops') })
  await expect(page.getByText('This file is not a lorebook in JSON.')).toBeVisible()
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    await expectFitsAt(page, 'lorebooks', width)
  }
})

test('[FP-145] [FP-159] the relationship graph with its list; the statistics page', async ({ page, request }) => {
  const id = await createCampaign(request, 'Tangled Ties')
  const url = `/api/v1/campaigns/${id}`
  const npc = ((await (await request.get(`${url}/scene`)).json()) as { present: { id: string; name: string }[] }).present[0]
  expect(npc).toBeTruthy()
  const rules = (await (await request.get(`${url}/rules`)).json()) as Record<string, unknown>
  await request.put(`${url}/rules`, { data: { ...rules, game_master_mode: true } })
  expect((await request.put(`${url}/npcs/${npc?.id}`, { data: { relationships: { player: 'owes a favour' } } })).status()).toBe(200)
  await request.put(`${url}/rules`, { data: { ...rules, game_master_mode: false } })

  await page.goto(`/campaigns/${id}/relationships`)
  const person = page.getByRole('list', { name: 'Characters and their relationships' }).getByRole('listitem', { name: npc?.name })
  await expect(person.getByRole('list', { name: `Relationships of ${npc?.name}` })).toContainText('→ Ash: owes a favour')
  await expect(page.getByTestId('graph').locator('canvas').first()).toBeAttached()
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    await expectFitsAt(page, 'relationships', width)
  }

  await page.getByRole('navigation', { name: 'Campaign' }).getByRole('link', { name: 'Statistics' }).click()
  await expect(page.getByRole('table', { name: 'Points' })).toContainText('free of')
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    await expectFitsAt(page, 'stats', width)
  }
})
