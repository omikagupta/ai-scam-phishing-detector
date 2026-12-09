// @vitest-environment jsdom
import { beforeEach, afterEach, expect, test, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import App from '../src/App.jsx'

const assessment = {
  analysis_id: 'test-id', risk_band: 'high', model_version: 'test',
  indicators: [{ code: '__proto__', explanation: '<img src="/example" id="payload">', weight: 3 }],
  limitations: ['Check the context.'],
}

beforeEach(() => window.history.replaceState(null, '', '/scan'))

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

test('malformed response is recoverable and editing invalidates the result', async () => {
  const fetch = vi.fn()
    .mockResolvedValueOnce(Response.json({}))
    .mockResolvedValueOnce(Response.json(assessment))
  vi.stubGlobal('fetch', fetch)
  const user = userEvent.setup()
  const { container } = render(<App />)
  await user.click(screen.getByRole('button', { name: 'Use example' }))
  await user.click(screen.getByRole('button', { name: 'Analyze message' }))
  expect((await screen.findByRole('alert')).textContent).toMatch(/invalid assessment/)
  await user.click(screen.getByRole('button', { name: 'Retry analysis' }))
  await screen.findByText('Strong warning signals')
  expect(screen.getByText('Warning signal').textContent).toBe('Warning signal')
  expect(container.querySelector('#payload')).toBeNull()
  expect(fetch.mock.calls[1][1].redirect).toBe('error')
  await user.type(screen.getByLabelText('Suspicious message'), ' new draft')
  expect(screen.queryByText('Strong warning signals')).toBeNull()
})

test('feedback handles expiry and hides the obsolete retry action', async () => {
  vi.stubGlobal('fetch', vi.fn()
    .mockResolvedValueOnce(Response.json(assessment))
    .mockResolvedValueOnce(new Response(null, { status: 404 })))
  const user = userEvent.setup()
  render(<App />)
  await user.click(screen.getByRole('button', { name: 'Use example' }))
  await user.click(screen.getByRole('button', { name: 'Analyze message' }))
  await user.click(await screen.findByText('Report an incorrect assessment'))
  await user.click(screen.getByRole('checkbox', { name: /I agree/ }))
  await user.click(screen.getByRole('button', { name: 'Send feedback' }))
  await screen.findByText(/This assessment expired/)
  expect(screen.queryByRole('button', { name: 'Send feedback' })).toBeNull()
})

test('an expired saved assessment retries anonymously without resending consent', async () => {
  const fetch = vi.fn()
    .mockResolvedValueOnce(Response.json({ available: true, account: 'tester', csrf: 'test-token' }))
    .mockResolvedValueOnce(new Response(null, { status: 401 }))
    .mockResolvedValueOnce(Response.json(assessment))
  vi.stubGlobal('fetch', fetch)
  const user = userEvent.setup()
  render(<App />)
  await user.click(screen.getByText('Account and saved history', { exact: true }))
  await screen.findByText('tester')
  await user.click(screen.getByRole('button', { name: 'Use example' }))
  await user.click(screen.getByRole('checkbox', { name: /Save this assessment/ }))
  await user.click(screen.getByRole('button', { name: 'Analyze message' }))
  expect((await screen.findByRole('alert')).textContent).toMatch(/session has ended/)
  expect(screen.queryByRole('checkbox', { name: /Save this assessment/ })).toBeNull()
  await user.click(screen.getByRole('button', { name: 'Retry analysis' }))
  await screen.findByText('Strong warning signals')
  expect(fetch.mock.calls[1][1].headers['X-Save-Assessment']).toBe('1')
  expect(fetch.mock.calls[2][1].headers['X-Save-Assessment']).toBeUndefined()
})
