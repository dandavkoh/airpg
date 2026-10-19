import { expect, test } from '@playwright/test'
import { createCampaign, expectFitsAt, WIDTHS } from './helpers'

// S48 against the real backend: the fake AI paints a 1x1 PNG. A portrait is requested and followed until
// it shows (job status), uploads work and their refusals are explained, the dialog is the lightbox.

// a real 1x1 PNG, the same the backend's tests use
const PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4z8AAAAMBAQDJ/pLvAAAAAElFTkSuQmCC',
  'base64',
)

test('[FP-130] [FP-133] [FP-131] [FP-156] a portrait is painted on request, uploads are checked, the lightbox closes', async ({ page, request }) => {
  const id = await createCampaign(request, 'Painted Faces')
  await page.goto(`/campaigns/${id}/character`)
  await expect(page.getByRole('img', { name: 'No picture of Ash yet' })).toBeVisible()
  await page.getByRole('button', { name: 'Picture of Ash' }).click()
  const dialog = page.getByRole('dialog', { name: 'Picture: Ash' })
  await dialog.getByRole('button', { name: 'Paint a picture' }).click()
  await expect(dialog.getByRole('img', { name: 'Picture of Ash' })).toBeVisible({ timeout: 15000 })
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    await expectFitsAt(page, 'picture-dialog', width)
  }

  const file = dialog.getByLabel('Upload a picture')
  await file.setInputFiles({ name: 'notes.txt', mimeType: 'text/plain', buffer: Buffer.from('hello') })
  await expect(dialog.getByText(/not a picture the game accepts/)).toBeVisible()
  await file.setInputFiles({ name: 'broken.png', mimeType: 'image/png', buffer: Buffer.from('not a png at all') })
  await expect(dialog.getByText(/Request ID: /)).toBeVisible()
  await file.setInputFiles({ name: 'ash.png', mimeType: 'image/png', buffer: PNG })
  await expect(dialog.getByText(/Request ID: /)).toBeHidden()
  await expect(dialog.getByRole('img', { name: 'Picture of Ash' })).toBeVisible()

  await page.keyboard.press('Escape')
  await expect(dialog).toBeHidden()
  await expect(page.getByRole('button', { name: 'Picture of Ash' }).getByRole('img', { name: 'Picture of Ash' })).toBeVisible()
  const jobs = (await (await request.get(`/api/v1/campaigns/${id}/images/jobs`)).json()) as { status: string }[]
  expect(jobs.map((j) => j.status)).toEqual(['done'])
})
