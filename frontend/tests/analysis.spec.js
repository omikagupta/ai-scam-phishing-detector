import { expect, test } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'

test('analyzes actual message and URL, and clears opt-in history', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('checkbox', { name: 'Keep result bands', exact: false }).check()
  await page.getByRole('button', { name: 'Use example' }).click()
  await page.getByRole('button', { name: 'Analyze message' }).click()
  await expect(page.getByText('Strong warning signals', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'URL', exact: true }).click()
  await page.getByRole('button', { name: 'Use example' }).click()
  await page.getByRole('button', { name: 'Analyze URL' }).click()
  await expect(page.getByText('Text before @', { exact: false })).toBeVisible()
  await page.getByRole('button', { name: 'Clear history' }).click()
  await expect(page.getByText('No assessments saved in this tab.')).toBeVisible()
})

test('submitted HTML is inert and absent from the result', async ({ page }) => {
  await page.goto('/')
  await page.getByLabel('Suspicious message').fill('<img id="injected" src="//invalid.example/">')
  await page.getByRole('button', { name: 'Analyze message' }).click()
  await expect(page.getByText('Few visible signals', { exact: true })).toBeVisible()
  await expect(page.locator('#injected')).toHaveCount(0)
})

test('dashboard and displayed result pass automated WCAG A/AA checks', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  for (const phase of ['empty', 'result']) {
    if (phase === 'result') {
      await page.getByRole('button', { name: 'Use example' }).click()
      await page.getByRole('button', { name: 'Analyze message' }).click()
      await expect(page.getByText('Strong warning signals', { exact: true })).toBeVisible()
    }
    const results = await new AxeBuilder({ page })
      .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()
    expect(results.violations).toEqual([])
  }
})
