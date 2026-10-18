import { expect, test } from '@playwright/test'
import { createCampaign, tabTo } from './helpers'

test('[NF-06] a created campaign is listed and still there after a reload', async ({ page, request }) => {
  await createCampaign(request, 'Reload Ridge')
  await page.goto('/')
  await expect(page.getByRole('article', { name: 'Reload Ridge' })).toContainText('Last played')
  await page.reload()
  await expect(page.getByRole('article', { name: 'Reload Ridge' })).toBeVisible()
})

test('[FP-101] a snapshot is saved and restored with the keyboard alone', async ({ page, request }) => {
  await createCampaign(request, 'Snapshot Vale')
  await page.goto('/')
  await tabTo(page, page.getByRole('link', { name: 'Snapshots: Snapshot Vale' }))
  await page.keyboard.press('Enter')
  await expect(page.getByRole('heading', { level: 1, name: 'Snapshots: Snapshot Vale' })).toBeVisible()

  await tabTo(page, page.getByRole('button', { name: 'Save snapshot' }))
  await page.keyboard.press('Enter')
  const list = page.getByRole('list', { name: 'Snapshots, newest first' })
  await expect(list.getByText('Saved by hand')).toBeVisible()

  await tabTo(page, list.getByRole('button', { name: /^Restore turn/ }).first())
  await page.keyboard.press('Enter')
  const dialog = page.getByRole('dialog', { name: 'Restore this snapshot?' })
  await tabTo(page, dialog.getByRole('button', { name: 'Restore', exact: true }))
  await page.keyboard.press('Enter')
  await expect(page.getByText(/^Snapshot of turn \d+ restored\.$/)).toBeVisible()
  await expect(dialog).toBeHidden()
  // the backend saved the state before restoring: the restore can be undone
  await expect(list.getByText('Before a restore')).toBeVisible()
})

test('[FP-100] deleting asks first and moves the campaign to the trash', async ({ page, request }) => {
  await createCampaign(request, 'Doomed Dale')
  await page.goto('/')
  await tabTo(page, page.getByRole('button', { name: 'Delete Doomed Dale' }))
  await page.keyboard.press('Enter')
  const dialog = page.getByRole('dialog', { name: 'Delete “Doomed Dale”?' })
  await page.keyboard.press('Escape')
  await expect(dialog).toBeHidden()
  await expect(page.getByRole('button', { name: 'Delete Doomed Dale' })).toBeFocused()

  await page.keyboard.press('Enter')
  await tabTo(page, dialog.getByRole('button', { name: 'Move to trash' }))
  await page.keyboard.press('Enter')
  await expect(page.getByText('“Doomed Dale” is in the trash now.')).toBeVisible()
  await expect(page.getByRole('article', { name: 'Doomed Dale' })).toHaveCount(0)
  await page.reload()
  await expect(page.getByRole('heading', { level: 1, name: 'Campaigns' })).toBeVisible()
  await expect(page.getByRole('article', { name: 'Doomed Dale' })).toHaveCount(0)
})
