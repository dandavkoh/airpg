import { expect, test, type APIRequestContext, type Page } from '@playwright/test'
import { createCampaign, expectFitsAt, expectNoSeriousAxeViolations, WIDTHS } from './helpers'

// S47 against the real backend: game master features are hidden without the mode (and refused by the
// backend, 403); with it a banner marks every view, tools and slash commands run, NPCs are edited, and the
// map graph offers a context menu and shift-drag for ways.

const nav = (page: Page) => page.getByRole('navigation', { name: 'Campaign' })

async function setGameMaster(request: APIRequestContext, id: string, on: boolean) {
  const url = `/api/v1/campaigns/${id}/rules`
  const rules = (await (await request.get(url)).json()) as Record<string, unknown>
  expect((await request.put(url, { data: { ...rules, game_master_mode: on } })).status()).toBe(200)
}

test('[FP-162] without the mode nothing of the game master shows, and the backend refuses it too', async ({ page, request }) => {
  const id = await createCampaign(request, 'Plain Play')
  expect((await request.post(`/api/v1/campaigns/${id}/admin/commands`, { data: { type: 'heal' } })).status()).toBe(403)
  expect((await request.get(`/api/v1/campaigns/${id}/story/plot`)).status()).toBe(403)
  await page.goto(`/campaigns/${id}/story`)
  await expect(page.getByRole('tab', { name: 'Story entries' })).toBeVisible()
  await expect(page.getByRole('tab', { name: 'Mysteries' })).toHaveCount(0)
  await expect(nav(page).getByRole('link', { name: 'Game master' })).toHaveCount(0)
  await expect(page.getByText('Game master mode is on.')).toHaveCount(0)
  await page.goto(`/campaigns/${id}`)
  await page.getByRole('textbox', { name: 'Your action' }).fill('/')
  await expect(page.getByRole('listbox', { name: 'Commands' }).getByRole('option', { name: /\/kill/ })).toHaveCount(0)
})

test('[FP-162] [FP-160] [FP-050] in the mode: banner, tools, slash commands with completion, NPC editing', async ({ page, request }) => {
  const id = await createCampaign(request, 'Master Play')
  await setGameMaster(request, id, true)
  await page.goto(`/campaigns/${id}`)
  await expect(page.getByText('Game master mode is on.')).toBeVisible()

  // slash command with completion, by keyboard
  const field = page.getByRole('textbox', { name: 'Your action' })
  await field.fill('')
  await field.pressSequentially('/awa')
  await expect(page.getByRole('option', { name: /\/awardxp/ })).toHaveAttribute('aria-selected', 'true')
  await page.keyboard.press('Tab')
  await expect(field).toHaveValue('/awardxp ')
  await field.pressSequentially('25')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('status', { name: 'Result of /awardxp' })).toContainText('Done.')
  await expectNoSeriousAxeViolations(page)

  // the game master page: a tool and an NPC edit
  await nav(page).getByRole('link', { name: 'Game master' }).click()
  await page.getByRole('combobox', { name: 'Tool' }).selectOption('advance_time')
  await page.getByRole('spinbutton', { name: 'Minutes' }).fill('30')
  await page.getByRole('button', { name: 'Run' }).click()
  await expect(page.getByText('Let time pass: done.')).toBeVisible()
  const npcs = page.getByRole('list', { name: 'Every NPC' })
  const first = npcs.getByRole('listitem').first()
  const name = (await first.getAttribute('aria-label')) ?? ''
  await first.getByRole('button', { name: `Edit ${name}` }).click()
  const dialog = page.getByRole('dialog', { name: `Edit ${name}` })
  await dialog.getByRole('textbox', { name: 'Short description' }).fill('Watches the road.')
  await expectNoSeriousAxeViolations(page)
  await dialog.getByRole('button', { name: 'Save' }).click()
  await expect(dialog).toBeHidden()
  const actor = (await (await request.get(`/api/v1/campaigns/${id}/admin/npcs`)).json()) as { name: string; short_description: string }[]
  expect(actor.find((a) => a.name === name)?.short_description).toBe('Watches the road.')
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    await expectFitsAt(page, 'game-master', width)
  }
})

/** Where Cytoscape drew a node, in page coordinates (read from the instance Cytoscape keeps on its box). */
async function nodeAt(page: Page, id: string): Promise<{ x: number; y: number }> {
  return page.getByTestId('graph').evaluate((box, nodeId) => {
    const cy = (box as HTMLElement & { _cyreg?: { cy?: { getElementById: (i: string) => { renderedPosition: () => { x: number; y: number } } } } })._cyreg?.cy
    const position = cy?.getElementById(nodeId).renderedPosition() ?? { x: 0, y: 0 }
    const rect = box.getBoundingClientRect()
    return { x: rect.left + position.x, y: rect.top + position.y }
  }, id)
}

test('[FP-066] the map graph: a context menu per place and a way by shift-drag', async ({ page, request }) => {
  const id = await createCampaign(request, 'Drawn Roads')
  const map = (await (await request.get(`/api/v1/campaigns/${id}/map/region`)).json()) as {
    region_id: string
    nodes: { id: string; name: string; region_id: string; here: boolean }[]
  }
  const inside = map.nodes.filter((n) => n.region_id === map.region_id)
  const here = inside.find((n) => n.here)
  const other = inside.find((n) => !n.here)
  expect(here && other).toBeTruthy()
  await page.goto(`/campaigns/${id}/map`)
  await expect(page.getByTestId('graph').locator('canvas').first()).toBeAttached()
  await page.waitForFunction(() => Boolean((document.querySelector('[data-testid="graph"]') as HTMLElement & { _cyreg?: { cy?: unknown } })?._cyreg?.cy))

  const start = await nodeAt(page, here?.id ?? '')
  await page.mouse.click(start.x, start.y, { button: 'right' })
  const menu = page.getByRole('menu', { name: 'Actions' })
  await menu.getByRole('menuitem', { name: `Add a way from ${here?.name}` }).click()
  await expect(page.getByRole('dialog', { name: `A new way from ${here?.name}` })).toBeVisible()
  await page.keyboard.press('Escape')

  const end = await nodeAt(page, other?.id ?? '')
  await page.keyboard.down('Shift')
  await page.mouse.move(start.x, start.y)
  await page.mouse.down()
  await page.mouse.move(end.x, end.y, { steps: 8 })
  await page.mouse.up()
  await page.keyboard.up('Shift')
  const dialog = page.getByRole('dialog', { name: `A new way from ${here?.name}` })
  await expect(dialog.getByRole('combobox', { name: 'Destination' })).toHaveValue(other?.id ?? '')
})
