import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { MIN_TEXT_CONTRAST, REQUIRED_TOKENS, TEXT_PAIRS } from '../src/design/tokens'

const WIDTHS = [375, 768, 1280] as const

// /_design exists only in the dev build (src/app/App.tsx); the Docker stack serves the production bundle
test.skip(Boolean(process.env.E2E_BASE_URL), '/_design is dev-only, not in the production bundle')

/** Every theme the switcher offers, i.e. every registered theme. */
async function registeredThemes(page: Page): Promise<string[]> {
  await page.goto('/_design')
  const options = page.getByLabel('Theme').locator('option')
  await expect(options.first()).toBeAttached() // the route is lazy: wait for it, never read an empty list
  const ids = await options.evaluateAll((nodes) => nodes.map((node) => (node as HTMLOptionElement).value))
  expect(ids.length, 'registered themes').toBeGreaterThanOrEqual(3)
  return ids
}

async function switchTheme(page: Page, id: string) {
  await page.goto('/_design')
  await page.getByLabel('Theme').selectOption(id)
  await expect(page.locator('html')).toHaveAttribute('data-theme', id)
}

/** WCAG relative-luminance contrast of two tokens, resolved by the browser to rgb(). */
async function contrast(page: Page, foreground: string, background: string): Promise<number> {
  return page.evaluate(
    ([fg, bg]) => {
      const resolve = (token: string) => {
        const probe = document.createElement('span')
        probe.style.color = `var(${token})`
        document.body.append(probe)
        const rgb = getComputedStyle(probe).color.match(/\d+(\.\d+)?/g)?.slice(0, 3).map(Number) ?? []
        probe.remove()
        if (rgb.length !== 3) throw new Error(`${token} did not resolve to a colour`)
        const [r = 0, g = 0, b = 0] = rgb.map((c) => {
          const s = c / 255
          return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4
        })
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
      }
      const [a, b] = [resolve(fg), resolve(bg)]
      return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)
    },
    [foreground, background] as const,
  )
}

test('[NF-15] /_design offers every registered theme and switches without reload', async ({ page }) => {
  const ids = await registeredThemes(page)
  expect(ids.length).toBeGreaterThanOrEqual(3)
  await page.evaluate(() => ((window as unknown as { marker: number }).marker = 1))
  for (const id of ids) {
    await page.getByLabel('Theme').selectOption(id)
    await expect(page.locator('html')).toHaveAttribute('data-theme', id)
  }
  expect(await page.evaluate(() => (window as unknown as { marker?: number }).marker)).toBe(1)
})

test('[NF-15] every registered theme passes the generic theme check', async ({ page }) => {
  test.slow()
  for (const id of await registeredThemes(page)) {
    await test.step(id, async () => {
      await switchTheme(page, id)

      const missing = await page.evaluate((tokens) => {
        const style = getComputedStyle(document.documentElement)
        return tokens.filter((token) => style.getPropertyValue(token).trim() === '')
      }, [...REQUIRED_TOKENS])
      expect(missing, `${id}: missing tokens`).toEqual([])

      const weak: string[] = []
      for (const [foreground, background] of TEXT_PAIRS) {
        const ratio = await contrast(page, foreground, background)
        if (ratio < MIN_TEXT_CONTRAST) weak.push(`${foreground} on ${background}: ${ratio.toFixed(2)}`)
      }
      expect(weak, `${id}: text pairs below ${MIN_TEXT_CONTRAST}:1`).toEqual([])

      // finished effects only: axe judges the resting state, not a frame of an animation
      await page.emulateMedia({ reducedMotion: 'reduce' })
      await page.waitForFunction(() =>
        document
          .getAnimations()
          .every((a) => a.playState !== 'running' || a.effect?.getComputedTiming().endTime === Infinity),
      ) // effects are finite; only the loading skeleton pulses forever
      const { violations } = await new AxeBuilder({ page }).analyze()
      const blocking = violations.filter((v) => v.impact === 'serious' || v.impact === 'critical')
      expect(blocking.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`), `${id}: axe`).toEqual([])

      for (const width of WIDTHS) {
        await page.setViewportSize({ width, height: 900 })
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
        expect(overflow, `${id} @ ${width}px: horizontal overflow`).toBeLessThanOrEqual(0)
        await page.screenshot({ path: test.info().outputPath(`${id}-${width}.png`), fullPage: true })
      }
      await page.setViewportSize({ width: 1280, height: 900 })
      await page.emulateMedia({ reducedMotion: 'no-preference' })
    })
  }
})

test('[NF-15] open overlays pass axe in every theme', async ({ page }) => {
  for (const id of await registeredThemes(page)) {
    await switchTheme(page, id)
    await page.emulateMedia({ reducedMotion: 'reduce' })
    await page.getByRole('button', { name: 'Open dialog' }).click()
    await expect(page.getByRole('dialog')).toBeVisible()
    const { violations } = await new AxeBuilder({ page }).include('[role="dialog"]').analyze()
    expect(violations.filter((v) => v.impact === 'serious' || v.impact === 'critical'), `${id}: dialog`).toEqual([])
    await page.keyboard.press('Escape')
    await expect(page.getByRole('button', { name: 'Open dialog' })).toBeFocused()
  }
})
