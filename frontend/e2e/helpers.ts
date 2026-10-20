import AxeBuilder from '@axe-core/playwright'
import { expect, type APIRequestContext, type Locator, type Page } from '@playwright/test'

export const WIDTHS = [375, 768, 1280] as const

/** A new game through the API, quicker than the form (`new-game.spec.ts` covers the form); the fake AI answers. */
export async function createCampaign(request: APIRequestContext, name: string): Promise<string> {
  const response = await request.post('/api/v1/campaigns', {
    data: {
      name,
      world_profile_id: 'frontier-fantasy',
      character: { name: 'Ash', class_name: 'Ranger', attributes: { dexterity: 13 } },
      seed: 11,
    },
  })
  expect(response.status(), await response.text()).toBe(201)
  const body = (await response.json()) as { campaign: { id: string } }
  return body.campaign.id
}

/** Moves the focus with Tab only, like a keyboard user, until `target` has it. */
export async function tabTo(page: Page, target: Locator, maxPresses = 40): Promise<void> {
  for (let i = 0; i < maxPresses; i += 1) {
    if (await target.evaluate((node) => node === document.activeElement)) return
    await page.keyboard.press('Tab')
  }
  throw new Error(`Tab never reached ${target.toString()}`)
}

/** `check` may be `expect.soft`, so a sweep over many screens reports every finding in one run. */
export async function expectNoSeriousAxeViolations(page: Page, check: typeof expect = expect): Promise<void> {
  // axe judges the resting state: finite effects (a fading die, a text reveal) end first
  await page.waitForFunction(() =>
    document.getAnimations().every((a) => a.playState !== 'running' || a.effect?.getComputedTiming().endTime === Infinity),
  )
  const { violations } = await new AxeBuilder({ page }).analyze()
  const blocking = violations.filter((v) => v.impact === 'serious' || v.impact === 'critical')
  check(blocking.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([])
}

/** axe without serious/critical findings, no horizontal overflow, and a full-page screenshot for the report. */
export async function expectFitsAt(page: Page, name: string, width: number, check: typeof expect = expect): Promise<void> {
  await expectNoSeriousAxeViolations(page, check)
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  check(overflow, `${name} at ${width}px`).toBeLessThanOrEqual(0)
  await page.screenshot({ path: `test-results/screens/${name}-${width}.png`, fullPage: true })
}
