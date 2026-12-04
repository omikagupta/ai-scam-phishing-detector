import { mkdir } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import { chromium } from '@playwright/test'

const output = new URL('../../docs/screenshots/', import.meta.url)
await mkdir(output, { recursive: true })
const browser = await chromium.launch()
try {
  const desktop = await browser.newPage({ viewport: { width: 1440, height: 1050 }, colorScheme: 'light' })
  await desktop.goto('http://127.0.0.1:8080/')
  await desktop.getByRole('button', { name: 'Use example' }).click()
  await desktop.getByRole('button', { name: 'Analyze message' }).click()
  await desktop.getByText('Strong warning signals', { exact: true }).waitFor()
  await desktop.screenshot({ path: fileURLToPath(new URL('assessment.png', output)), fullPage: true })
  const phone = await browser.newPage({ viewport: { width: 390, height: 844 }, colorScheme: 'dark', isMobile: true })
  await phone.goto('http://127.0.0.1:8080/')
  await phone.getByRole('button', { name: 'URL', exact: true }).click()
  await phone.getByRole('button', { name: 'Use example' }).click()
  await phone.getByRole('button', { name: 'Analyze URL' }).click()
  await phone.getByText('Strong warning signals', { exact: true }).waitFor()
  await phone.screenshot({ path: fileURLToPath(new URL('mobile.png', output)), fullPage: true })
} finally {
  await browser.close()
}
