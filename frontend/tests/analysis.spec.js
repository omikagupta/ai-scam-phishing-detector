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

test('mobile dark mode supports keyboard navigation and clears the active draft', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 780 })
  await page.emulateMedia({ colorScheme: 'dark' })
  await page.goto('/')
  await page.keyboard.press('Tab')
  await expect(page.getByRole('link', { name: 'Skip to analysis' })).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page.locator('#workspace')).toBeFocused()
  await page.getByRole('button', { name: 'URL', exact: true }).click()
  await page.getByRole('button', { name: 'Use example' }).click()
  const input = page.getByLabel('Suspicious URL')
  await expect(input).toBeFocused()
  await page.getByRole('button', { name: 'Analyze URL' }).click()
  await expect(page.getByRole('heading', { name: 'Assessment', exact: true })).toBeFocused()
  await expect(page.getByText('Text before @', { exact: false })).toBeVisible()
  const results = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()
  expect(results.violations).toEqual([])
  await page.getByRole('button', { name: 'Clear draft' }).click()
  await expect(input).toHaveValue('')
  await expect(input).toBeFocused()
  await expect(page.getByRole('heading', { name: 'Strong warning signals' })).toHaveCount(0)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(360)
})
