import { expect, test } from '@playwright/test'
import { createCampaign, expectFitsAt, WIDTHS } from './helpers'

// S26 against the real backend with the fake AI: "I attack" makes the player attack the first present
// character, who strikes back in the NPC turn (`tests/e2e_server.py`). A game master edit makes that
// character hostile first, so the fight goes on after the round. The fixed seed makes Ash win the
// initiative, so the attack is carried out before the NPC's turn.

test('[FP-095] [FP-096] [FP-097] a combat round: attack card, the NPC strikes back, health bars and combat state', async ({
  page,
  request,
}) => {
  const id = await createCampaign(request, 'First Blood')
  const url = `/api/v1/campaigns/${id}`
  const npc = ((await (await request.get(`${url}/scene`)).json()) as { present: { id: string; name: string }[] }).present[0]
  expect(npc).toBeDefined()
  const rules = (await (await request.get(`${url}/rules`)).json()) as Record<string, unknown>
  expect((await request.put(`${url}/rules`, { data: { ...rules, game_master_mode: true } })).status()).toBe(200)
  expect((await request.put(`${url}/npcs/${npc?.id}`, { data: { is_hostile: true } })).status()).toBe(200)

  await page.goto(`/campaigns/${id}`)
  const scene = page.getByRole('complementary', { name: 'Scene' })
  const npcHealth = scene.getByRole('meter', { name: `Health of ${npc?.name}` })
  await expect(npcHealth).toBeVisible()
  const before = Number(await npcHealth.getAttribute('aria-valuenow'))
  await expect(scene.getByText('In combat')).toBeHidden()

  const input = page.getByRole('textbox', { name: 'Your action' })
  await input.fill(`I attack ${npc?.name}.`)
  await input.press('Enter')
  const attack = page.getByRole('region', { name: `Attack: Ash against ${npc?.name}` })
  await expect(attack).toBeVisible()
  await expect(attack).toContainText(/Hit|Miss/)
  const others = page.getByRole('region', { name: 'The others act' })
  await expect(others).toContainText('The blow is answered at once.')
  await expect(others.getByRole('region', { name: `Attack: ${npc?.name} against Ash` })).toBeVisible()

  await expect(page.getByRole('region', { name: 'Roll for initiative!' })).toBeVisible()
  await expect(scene.getByText('In combat')).toBeVisible()
  const order = scene.getByRole('region', { name: 'Initiative order' })
  await expect(order).toContainText('Ash (you)')
  await expect(order).toContainText(npc?.name ?? '')
  const after = Number(await npcHealth.getAttribute('aria-valuenow'))
  const hit = (await attack.textContent())?.includes('Damage')
  expect(after < before).toBe(Boolean(hit))
  await expect(scene.getByRole('meter', { name: 'Your health' })).toBeVisible()

  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    if (width < 768) await page.getByRole('button', { name: 'Scene', exact: true }).click()
    await expectFitsAt(page, 'combat', width)
    if (width < 768) await page.getByRole('button', { name: 'Story', exact: true }).click()
  }
})
