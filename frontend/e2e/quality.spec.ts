// F8 acceptance (S50): every route in every registered theme and at 375/768/1280 px, the German UI
// without gaps, the keyboard alone, UI and campaign in different languages, and a long story log.
import { readdirSync, readFileSync } from 'node:fs'
import { expect, test, type APIRequestContext, type ConsoleMessage, type Page } from '@playwright/test'
import type catalog from '../src/i18n/locales/en/common.json'
import { createCampaign, expectFitsAt, expectNoSeriousAxeViolations, tabTo, WIDTHS } from './helpers'

/** Theme ids are the folders under src/themes, as for the lint rule (eslint.config.js). */
const THEMES = readdirSync(new URL('../src/themes', import.meta.url), { withFileTypes: true })
  .filter((entry) => entry.isDirectory())
  .map((entry) => entry.name)
const read = (language: string) =>
  JSON.parse(readFileSync(new URL(`../src/i18n/locales/${language}/common.json`, import.meta.url), 'utf8')) as typeof catalog
const en = read('en')
const de = read('de')
const LOADING = { en: en.ui.loading, de: de.ui.loading }

interface Campaign {
  id: string
  /** Someone in the start scene, for `/characters/:actorId`. */
  npcId: string
}

async function campaignWithGm(request: APIRequestContext, name: string): Promise<Campaign> {
  const id = await createCampaign(request, name)
  const url = `/api/v1/campaigns/${id}/rules`
  const rules = (await (await request.get(url)).json()) as Record<string, unknown>
  expect((await request.put(url, { data: { ...rules, game_master_mode: true } })).status()).toBe(200)
  const scene = (await (await request.get(`/api/v1/campaigns/${id}/scene`)).json()) as { present: { id: string }[] }
  const npcId = scene.present[0]?.id
  expect(npcId, 'someone in the start scene').toBeTruthy()
  return { id, npcId: npcId ?? '' }
}

/** Every route of the app (src/app/App.tsx); the game-master screen with the mode on. */
function routes({ id, npcId }: Campaign): Record<string, string> {
  const c = `/campaigns/${id}`
  return {
    campaigns: '/',
    'new-game': '/new',
    adventure: c,
    character: `${c}/character`,
    npc: `${c}/characters/${npcId}`,
    map: `${c}/map`,
    news: `${c}/news`,
    party: `${c}/party`,
    factions: `${c}/factions`,
    quests: `${c}/quests`,
    relationships: `${c}/relationships`,
    story: `${c}/story`,
    lorebooks: `${c}/lorebooks`,
    stats: `${c}/stats`,
    'game-master': `${c}/game-master`,
    calendar: `${c}/calendar`,
    rules: `${c}/rules`,
    snapshots: `${c}/snapshots`,
    'world-profiles': '/world-profiles',
    'world-profile-choose': '/world-profiles/new',
    'world-profile-new': '/world-profiles/new?from=frontier-fantasy',
    'world-profile-shipped': '/world-profiles/frontier-fantasy',
    settings: '/settings',
    diagnostics: '/diagnostics',
    'not-found': '/nowhere',
  }
}

/** Preferences before the first script runs: UI language, app theme and the campaign's override. */
async function prefer(page: Page, prefs: Record<string, string>) {
  await page.addInitScript((values) => {
    for (const [key, value] of Object.entries(values)) localStorage.setItem(key, value)
  }, prefs)
}

/** The screen is there: its heading shows and nothing is loading any more. */
async function ready(page: Page, language: keyof typeof LOADING = 'en') {
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  await expect(page.getByText(LOADING[language])).toHaveCount(0)
}

/** Collects the dev build's warning for a key no catalog has (src/i18n/index.ts). */
function missingKeys(page: Page): string[] {
  const missing: string[] = []
  page.on('console', (message: ConsoleMessage) => {
    if (message.text().startsWith('i18n: missing')) missing.push(message.text())
  })
  return missing
}

for (const theme of THEMES) {
  test(`[NF-15] [NF-06] every route in the ${theme} theme passes axe and fits 375, 768 and 1280 px`, async ({ page, request }) => {
    test.setTimeout(10 * 60_000)
    const campaign = await campaignWithGm(request, `Sweep ${theme}`)
    await prefer(page, { 'app-theme': theme, [`campaign-theme:${campaign.id}`]: theme })
    await page.emulateMedia({ reducedMotion: 'reduce' }) // axe judges the resting state, not a frame of an effect
    const missing = missingKeys(page)
    for (const [name, path] of Object.entries(routes(campaign))) {
      await test.step(name, async () => {
        for (const width of WIDTHS) {
          await page.setViewportSize({ width, height: 900 })
          await page.goto(path)
          await ready(page)
          await expect(page.locator('html')).toHaveAttribute('data-theme', theme)
          await expectFitsAt(page, `${theme}/${name}`, width, expect.soft)
        }
      })
    }
    expect(missing).toEqual([])
  })
}

test('[NF-12] every route in German: no missing translation, axe clean', async ({ page, request }) => {
  test.setTimeout(5 * 60_000)
  const campaign = await campaignWithGm(request, 'Sweep Deutsch')
  await prefer(page, { 'ui-language': 'de' })
  await page.emulateMedia({ reducedMotion: 'reduce' })
  const missing = missingKeys(page)
  for (const [name, path] of Object.entries(routes(campaign))) {
    await test.step(name, async () => {
      await page.goto(path)
      await ready(page, 'de')
      await expect(page.locator('html')).toHaveAttribute('lang', 'de')
      await expectNoSeriousAxeViolations(page, expect.soft)
      await page.screenshot({ path: `test-results/screens/de/${name}-1280.png`, fullPage: true })
    })
  }
  expect(missing).toEqual([])
})

test('[NF-12] UI in German plays an English campaign, UI in English a German one', async ({ page, request }) => {
  const english = await createCampaign(request, 'English Tale')
  const created = await request.post('/api/v1/campaigns', {
    data: {
      name: 'Deutsche Sage',
      world_profile_id: 'frontier-fantasy',
      language: 'de',
      character: { name: 'Ash', class_name: 'Ranger', attributes: { dexterity: 13 } },
      seed: 11,
    },
  })
  expect(created.status(), await created.text()).toBe(201)
  const german = ((await created.json()) as { campaign: { id: string } }).campaign.id
  await page.emulateMedia({ reducedMotion: 'reduce' }) // axe judges the finished roll card, not a frame of the dice
  const missing = missingKeys(page)

  for (const [ui, campaign, story, input] of [
    ['de', english, 'en', de.adventure.input.label],
    ['en', german, 'de', en.adventure.input.label],
  ] as const) {
    await test.step(`UI ${ui}, campaign ${story}`, async () => {
      await page.goto('/settings')
      await page.evaluate((language) => localStorage.setItem('ui-language', language), ui)
      await page.goto(`/campaigns/${campaign}`)
      await expect(page.locator('html')).toHaveAttribute('lang', ui)
      const log = page.getByRole('region', { name: ui === 'de' ? de.adventure.storySoFar : en.adventure.storySoFar })
      await expect(log.locator(`[lang="${story}"]`).first()).toBeVisible()
      await page.getByRole('textbox', { name: input }).fill('I look around the green.')
      await page.keyboard.press('Enter')
      await expect(log.getByText('I look around the green.')).toBeVisible()
      // the turn is done once its progress (with the cancel button) is gone; its narration is in the campaign language
      const cancel = ui === 'de' ? de.adventure.cancelTurn : en.adventure.cancelTurn
      await expect(page.getByRole('button', { name: cancel })).toBeHidden({ timeout: 15_000 })
      await expect(log.locator(`[lang="${story}"]`).last()).toBeVisible()
      await expectNoSeriousAxeViolations(page)
    })
  }
  expect(missing).toEqual([])
})

test('[F8] keyboard: every focus stop shows its focus, and a turn and a move need no mouse', async ({ page, request }) => {
  const name = `Keyboard Ford ${test.info().repeatEachIndex + 1}`
  await createCampaign(request, name)
  const unseen: string[] = []
  const checkStops = async (where: string, stops: number) => {
    await page.locator('body').focus()
    for (let i = 0; i < stops; i += 1) {
      await page.keyboard.press('Tab')
      const stop = await page.evaluate(() => {
        const node = document.activeElement
        if (!node || node === document.body) return null
        const style = getComputedStyle(node)
        const ring = (style.outlineStyle !== 'none' && parseFloat(style.outlineWidth) > 0) || style.boxShadow !== 'none'
        return { ring, label: `${node.tagName.toLowerCase()} "${(node.getAttribute('aria-label') ?? node.textContent ?? '').trim().slice(0, 40)}"` }
      })
      if (stop && !stop.ring) unseen.push(`${where}: ${stop.label}`)
    }
  }

  await page.goto('/')
  await ready(page)
  await checkStops('campaigns', 25)
  await tabTo(page, page.getByRole('link', { name: `Play ${name}` }), 400) // the suite's other campaigns come first
  await page.keyboard.press('Enter')
  const input = page.getByRole('textbox', { name: en.adventure.input.label })
  await expect(input).toBeVisible()
  await ready(page)
  await checkStops('adventure', 45)

  await tabTo(page, input, 80)
  await page.keyboard.type('I wave to Hedda.')
  await page.keyboard.press('Enter')
  await expect(page.getByText('I wave to Hedda.')).toBeVisible()
  // exits are disabled while a turn runs; it is over once its cancel button is gone
  await expect(page.getByRole('button', { name: en.adventure.cancelTurn })).toBeHidden({ timeout: 15_000 })

  const exit = page.getByRole('button', { name: /^To / }).first()
  await tabTo(page, exit, 120)
  await page.keyboard.press('Enter')
  // the story says where you went (`adventure.moved`)
  const moved = new RegExp(`^${en.adventure.moved.split('{{place}}')[0]}`)
  await expect(page.getByText(moved)).toBeVisible({ timeout: 15_000 })
  expect(unseen, 'focus stops without a visible focus indicator').toEqual([])
})

test('[FP-140] a full story log (200 entries) opens fast and typing stays responsive', async ({ page, request }) => {
  const id = await createCampaign(request, 'Long Road')
  // the backend's own entries, repeated to the loaded maximum (HISTORY_LIMIT): measurement only
  await page.route('**/api/v1/campaigns/*/history?*', async (route) => {
    const entries = (await (await route.fetch()).json()) as { id: string }[]
    const long = Array.from({ length: 200 }, (_, i) => ({ ...entries[i % entries.length], id: `long-${i}` }))
    await route.fulfill({ json: long })
  })
  const started = Date.now()
  await page.goto(`/campaigns/${id}`)
  const log = page.getByRole('region', { name: en.adventure.storySoFar })
  await expect(log.locator('ol > li')).toHaveCount(200)
  const openMs = Date.now() - started

  await page.getByRole('textbox', { name: en.adventure.input.label }).focus()
  // one keystroke: from the key to the next frame with the character in the field
  await page.evaluate(() => {
    const field = document.activeElement as HTMLTextAreaElement
    const probe = window as unknown as { keyMs?: Promise<number> }
    probe.keyMs = new Promise((resolve) => {
      field.addEventListener('keydown', () => {
        const before = performance.now()
        field.addEventListener('input', () => requestAnimationFrame(() => resolve(performance.now() - before)), { once: true })
      }, { once: true })
    })
  })
  await page.keyboard.type('a')
  const inputMs = await page.evaluate(() => (window as unknown as { keyMs: Promise<number> }).keyMs)
  console.log(`story log with 200 entries: open ${openMs} ms, key to next frame ${Math.round(inputMs)} ms`)
  expect(openMs).toBeLessThan(3000)
  expect(inputMs).toBeLessThan(100)
})
