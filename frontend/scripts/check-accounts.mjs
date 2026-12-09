import { randomBytes } from 'node:crypto'
import { chromium, expect } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'

const browser = await chromium.launch()
try {
  const context = await browser.newContext({ viewport: { width: 390, height: 844 } })
  const page = await context.newPage()
  // Keep this functional journey within the gateway's 30/minute per-IP budget.
  // Reserve dispatch times before waiting so overlapping reads are paced too.
  let nextDispatch = 0
  await page.route('**/api/v1/**', async route => {
    const now = performance.now()
    const dispatch = Math.max(now, nextDispatch)
    nextDispatch = dispatch + 2100
    if (dispatch > now) await new Promise(resolve => setTimeout(resolve, dispatch - now))
    await route.continue()
  })
  const username = 'browser_' + randomBytes(8).toString('hex')
  const password = randomBytes(20).toString('hex')
  for (const [path, title] of [['/threats', 'Threat library'], ['/scan', 'Scanner']]) {
    const response = await page.goto('http://127.0.0.1:8080' + path)
    expect(response.status()).toBe(200)
    await expect(page.getByRole('heading', { name: title, exact: true })).toBeVisible()
  }
  await page.getByText('Account and saved history', { exact: true }).click()
  await page.getByRole('button', { name: 'Create account' }).click()
  await page.getByLabel('Username').fill(username)
  await page.getByLabel('Password', { exact: true }).fill(password)
  const accessibility = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()
  expect(accessibility.violations).toEqual([])
  await page.getByRole('button', { name: 'Register', exact: true }).click()
  await expect(page.getByText('Account created. Sign in with your username and password.')).toBeVisible()
  await page.getByLabel('Username').fill(username)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Log in', exact: true }).click()
  const save = page.getByRole('checkbox', { name: /Save this assessment/ })
  await expect(save).toBeVisible()
  await expect(save).not.toBeChecked()
  const cookie = (await page.context().cookies()).find(item => item.name === '__Host-signal_session')
  expect(cookie).toMatchObject({ secure: true, httpOnly: true, sameSite: 'Strict', path: '/' })

  await page.getByRole('button', { name: 'Use example' }).click()
  await save.check()
  await page.getByRole('button', { name: 'Analyze message' }).click()
  await expect(page.getByText('Strong warning signals', { exact: true })).toBeVisible()
  await expect(save).not.toBeChecked()
  await page.getByRole('button', { name: 'Show saved history' }).click()
  await expect(page.getByText(/Message · high · rules/)).toBeVisible()
  const history = page.getByRole('region', { name: 'Saved history', exact: true })
  await history.getByLabel('Type').selectOption('url')
  await history.getByRole('button', { name: 'Search history' }).click()
  await expect(history.getByText('No saved assessments match these filters.')).toBeVisible()
  await history.getByLabel('Type').selectOption('text')
  await history.getByRole('button', { name: 'Search history' }).click()
  await history.getByRole('button', { name: 'Delete assessment' }).click()
  await expect(history.getByRole('button', { name: 'Cancel' })).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(history.getByRole('button', { name: 'Delete assessment' })).toBeFocused()
  await expect(history.getByText(/Message · high · rules/)).toBeVisible()
  await history.getByRole('button', { name: 'Delete assessment' }).click()
  await history.getByRole('button', { name: 'Confirm deletion' }).click()
  await expect(history.getByText('No saved assessments match these filters.')).toBeVisible()
  await expect(history.getByRole('heading', { name: 'Saved history' })).toBeFocused()
  const historyAccessibility = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()
  expect(historyAccessibility.violations).toEqual([])
  await page.getByText('Delete your account', { exact: true }).click()
  await page.getByLabel('Confirm your password').fill(password)
  const [deletion] = await Promise.all([
    page.waitForResponse(response => new URL(response.url()).pathname === '/api/v1/account/delete' &&
      response.request().method() === 'POST'),
    page.getByRole('button', { name: 'Permanently delete account' }).click(),
  ])
  expect(deletion.status()).toBe(204)
  await expect(page.getByText('Account and saved history deleted.')).toBeVisible()
  expect((await page.context().cookies()).some(item => item.name === '__Host-signal_session')).toBe(false)
  console.log('Mobile browser registration, accessibility, secure session, consent and deletion passed.')
} finally {
  await browser.close()
}
