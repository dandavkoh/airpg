import { expect, test } from '@playwright/test'

// /_design exists only in the dev build (src/app/App.tsx); the Docker stack serves the production bundle
test.skip(Boolean(process.env.E2E_BASE_URL), '/_design is dev-only, not in the production bundle')

// a phone with touch input, as the player reported it
test.use({ viewport: { width: 375, height: 812 }, hasTouch: true, isMobile: true })

test('[FP-003] "Continue" stays put while pressed, and one tap closes the thrown die', async ({ page }) => {
  await page.goto('/_design')
  await page.getByRole('button', { name: 'Replay effects' }).tap()
  const proceed = page.getByRole('button', { name: 'Continue' })
  await expect(proceed).toBeVisible({ timeout: 10_000 })
  await expect(proceed).toHaveCSS('opacity', '1') // fully faded in

  // hold it pressed (:active) the way a finger does; it may sink a pixel, never slide sideways, or the
  // finger is no longer on it when lifted and the tap is lost
  const resting = await proceed.boundingBox()
  const cdp = await page.context().newCDPSession(page)
  await cdp.send('DOM.enable')
  await cdp.send('CSS.enable')
  const { root } = await cdp.send('DOM.getDocument')
  const { nodeId } = await cdp.send('DOM.querySelector', { nodeId: root.nodeId, selector: '.dice-roll-continue' })
  await cdp.send('CSS.forcePseudoState', { nodeId, forcedPseudoClasses: ['active'] })
  const pressed = await proceed.boundingBox()
  await cdp.send('CSS.forcePseudoState', { nodeId, forcedPseudoClasses: [] })
  expect(resting).not.toBeNull()
  expect(pressed?.x).toBeCloseTo(resting?.x ?? Number.NaN, 0)
  expect(Math.abs((pressed?.y ?? 0) - (resting?.y ?? 0))).toBeLessThanOrEqual(1)

  await proceed.tap()
  await expect(page.locator('.dice-roll')).toHaveCount(0)
  await expect(proceed).toHaveCount(0)
})
