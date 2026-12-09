import process from 'node:process'
import { expect, test } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'

test('analyzes actual message and URL, and clears opt-in history', async ({ page }) => {
  await page.goto('/scan')
  await page.getByRole('link', { name: 'Session history' }).click()
  await page.getByRole('checkbox', { name: 'Keep result bands', exact: false }).check()
  await page.getByRole('link', { name: 'Scanner', exact: true }).click()
  await page.getByRole('button', { name: 'Use example' }).click()
  await page.getByRole('button', { name: 'Analyze message' }).click()
  await expect(page.getByText('Strong warning signals', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'URL', exact: true }).click()
  await page.getByRole('button', { name: 'Use example' }).click()
  await page.getByRole('button', { name: 'Analyze URL' }).click()
  await expect(page.getByText('Text before @', { exact: false })).toBeVisible()
  await page.getByRole('link', { name: 'Session history' }).click()
  await page.getByRole('button', { name: 'Clear history' }).click()
  await expect(page.getByText('No assessments saved in this tab.')).toBeVisible()
})

test('submitted HTML is inert and absent from the result', async ({ page }) => {
  await page.goto('/scan')
  await page.getByLabel('Suspicious message').fill('<img id="injected" src="//invalid.example/">')
  await page.getByRole('button', { name: 'Analyze message' }).click()
  await expect(page.getByText('Few visible signals', { exact: true })).toBeVisible()
  await expect(page.locator('#injected')).toHaveCount(0)
})

test('dashboard and displayed result pass automated WCAG A/AA checks', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/scan')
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
  await page.goto('/scan')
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


test('library transfers an inert example and exports derived evidence only', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: /Think before/ })).toBeVisible()
  if (process.env.SIGNAL_CAPTURE_WEBSITE === '1') {
    await page.setViewportSize({ width: 1440, height: 970 })
    await page.emulateMedia({ colorScheme: 'dark' })
    await page.screenshot({ path: '../docs/images/website-home.png' })
  }
  await page.getByRole('link', { name: 'Threat library', exact: true }).click()
  await page.reload()
  if (process.env.SIGNAL_CAPTURE_WEBSITE === '1') {
    await page.setViewportSize({ width: 390, height: 844 })
    await expect(page.getByRole('heading', { level: 1, name: 'Threat library' })).toBeVisible()
    await page.evaluate(() => window.scrollTo(0, 0))
    await page.screenshot({ path: '../docs/images/website-threats-mobile.png' })
  }
  await page.getByLabel('Example type').selectOption('URL')
  await expect(page.getByRole('heading', { name: 'Misleading URLs' })).toBeVisible()
  await page.getByRole('button', { name: 'Try in Scanner' }).click()
  await expect(page).toHaveURL(/\/scan$/)
  const input = page.getByLabel('Suspicious URL')
  const example = await input.inputValue()
  expect(example).toContain('example')
  await page.getByRole('button', { name: 'Analyze URL' }).click()
  const [download] = await Promise.all([
    page.waitForEvent('download'), page.getByRole('button', { name: 'Download summary' }).click(),
  ])
  const stream = await download.createReadStream()
  let report = ''
  for await (const chunk of stream) report += chunk
  expect(report).toContain('Signal Check assessment')
  expect(report).not.toContain(example)
  await page.getByRole('link', { name: 'Session history' }).click()
  await expect(page.getByText('Session history is off.')).toBeVisible()
  await page.getByRole('checkbox', { name: /Keep result bands/ }).check()
  await page.reload()
  await expect(page.getByRole('checkbox', { name: /Keep result bands/ })).not.toBeChecked()
})


test('checks readiness only on request and handles an unavailable service', async ({ page }) => {
  let checks = 0
  await page.route('**/health/ready', route => {
    checks += 1
    return route.fulfill({ status: 503 })
  })
  await page.goto('/about')
  await expect(page.getByText('Not checked yet.')).toBeVisible()
  expect(checks).toBe(0)
  await page.getByRole('button', { name: 'Check service status' }).click()
  await expect(page.getByText(/Service status unavailable/)).toBeVisible()
  expect(checks).toBe(1)
})


test('product pages support direct navigation and fit a mobile viewport', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 780 })
  for (const [path, name] of [
    ['/', /Think before/], ['/safety', 'Safety centre'], ['/how-it-works', 'How it works'],
    ['/privacy', 'Privacy and limitations'], ['/history', 'Session history'],
  ]) {
    await page.goto(path)
    await expect(page.getByRole('heading', { level: 1, name })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(360)
  }
  await page.goto('/')
  expect((await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()).violations).toEqual([])
})
