import { readdirSync } from 'node:fs'
import { expect, test, type Page } from '@playwright/test'
import { createCampaign, expectFitsAt, expectNoSeriousAxeViolations } from './helpers'

// F4 against the real backend with the fake AI (`tests/e2e_server.py`): every turn makes a check and
// finds a coin, every move generates a new place. Once per registered theme (one folder each).
const THEMES = readdirSync(new URL('../src/themes', import.meta.url), { withFileTypes: true })
  .filter((entry) => entry.isDirectory())
  .map((entry) => entry.name)

const input = (page: Page) => page.getByRole('textbox', { name: 'Your action' })
const playerActions = (page: Page) => page.getByText('You', { exact: true })
const scene = (page: Page) => page.getByRole('complementary', { name: 'Scene' })
const rollCards = (page: Page) => page.getByRole('region', { name: /^Roll:/ })

/** Opens the campaign with the player's theme override set (a preference, NF-15). */
async function open(page: Page, campaignId: string, theme?: string) {
  if (theme) {
    await page.addInitScript(
      ([key, value]) => localStorage.setItem(key, value),
      [`campaign-theme:${campaignId}`, theme] as const,
    )
  }
  await page.goto(`/campaigns/${campaignId}`)
  await expect(input(page)).toBeVisible()
}

/** One turn through the keyboard; done when its roll card and changes show and the input is free. */
async function play(page: Page, text: string, turn: number) {
  await input(page).fill(text)
  await input(page).press('Enter')
  await expect(rollCards(page)).toHaveCount(turn)
  await expect(page.getByRole('button', { name: 'Cancel turn' })).toBeHidden()
  await expect(page.getByRole('region', { name: 'What changed' }).last()).toContainText('Copper Coin')
}

/** Through the first exit; the story then says where the player went, the scene shows the new place. */
async function moveOn(page: Page) {
  const panel = scene(page)
  const before = await panel.getByRole('heading', { level: 2 }).textContent()
  await panel.getByRole('button', { name: /^To / }).first().click()
  await expect(page.getByText(/^You go on to /).last()).toBeVisible()
  await expect(panel.getByRole('heading', { level: 2 })).not.toHaveText(before ?? '')
}

for (const theme of THEMES) {
  test(`[FP-140] [NF-15] three turns and a move in the ${theme} theme`, async ({ page, request }) => {
    const id = await createCampaign(request, `Turns ${theme}`)
    await open(page, id, theme)
    await expect(page.locator('html')).toHaveAttribute('data-theme', theme)
    for (const [index, text] of ['I look around.', 'I listen at the door.', 'I search the grass.'].entries()) {
      await play(page, text, index + 1)
    }
    await expect(playerActions(page)).toHaveCount(3)
    await expectNoSeriousAxeViolations(page)
    await moveOn(page)
    await expectFitsAt(page, `adventure-${theme}`, 1280)
  })
}

test('[FP-156] at 375 px: three turns, a move, and input plus newest paragraph without scrolling', async ({
  page,
  request,
}) => {
  await page.setViewportSize({ width: 375, height: 812 })
  const id = await createCampaign(request, 'Pocket Turns')
  await open(page, id)
  for (const turn of [1, 2, 3]) await play(page, `Turn ${turn}: I look around.`, turn)

  const fitsWithoutScrolling = async () => {
    expect(await page.evaluate(() => document.documentElement.scrollHeight - window.innerHeight)).toBeLessThanOrEqual(0)
    await expect(input(page)).toBeInViewport()
    // the story does not follow new text by itself: one tap on "to the end" shows the newest paragraph
    const toEnd = page.getByRole('button', { name: '↓ Jump to the end' })
    if (await toEnd.isVisible()) await toEnd.click()
    await expect(page.getByRole('region', { name: 'Story so far' }).locator('p').last()).toBeInViewport()
    await expect(toEnd).toBeHidden()
  }
  await fitsWithoutScrolling()
  await expectFitsAt(page, 'adventure-story', 375)

  await page.getByRole('button', { name: 'Scene', exact: true }).click()
  await expect(scene(page)).toBeVisible()
  await expectFitsAt(page, 'adventure-scene', 375)
  await scene(page).getByRole('button', { name: /^To / }).first().click()
  await expect(page.getByText(/^You go on to /).last()).toBeVisible() // back to the story after the move
  await expect(scene(page)).toBeHidden()
  await fitsWithoutScrolling()
})

test('[FP-016] a reload during a turn ends on the backend’s final state', async ({ page, request }) => {
  const id = await createCampaign(request, 'Reload Mid-Turn')
  await open(page, id)
  await input(page).fill('I wait for the rain.')
  await input(page).press('Enter')
  await page.reload() // the turn may still run (followed again) or have finished (read from history)
  await expect(input(page)).toBeVisible()
  await expect(page.getByRole('button', { name: 'Cancel turn' })).toBeHidden()
  const history = (await (await request.get(`/api/v1/campaigns/${id}/history`)).json()) as { role: string }[]
  const actions = history.filter((entry) => entry.role === 'user').length
  expect(actions).toBe(1)
  await expect(playerActions(page)).toHaveCount(actions)
  await expect(page.getByText('I wait for the rain.')).toHaveCount(1)
})

test('[NF-15] with reduced motion every effect is a plain fade', async ({ page, request }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  const id = await createCampaign(request, 'Still Waters')
  await open(page, id)
  await play(page, 'I look around.', 1)
  const names = await page
    .locator('[class*="effect-"]')
    .evaluateAll((nodes) => nodes.map((node) => getComputedStyle(node).animationName))
  expect(names.length).toBeGreaterThan(0)
  expect(new Set(names)).toEqual(new Set(['effect-fade']))
})
