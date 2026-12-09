// @vitest-environment jsdom
import { afterEach, expect, test, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import AccountPanel from '../src/AccountPanel.jsx'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

test('keyboard focus returns to the row after cancellation and to history after deletion', async () => {
  const session = { available: true, account: 'tester', csrf: 'test-token' }
  const row = { id: 'assessment-id', kind: 'text', band: 'high', version: 'rules-v1',
    created_at: '2026-12-01T00:00:00Z' }
  const fetch = vi.fn()
    .mockResolvedValueOnce(Response.json(session))
    .mockResolvedValueOnce(Response.json([row]))
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
  vi.stubGlobal('fetch', fetch)
  const user = userEvent.setup()
  render(<AccountPanel session={session} setSession={vi.fn()} revision={0} refresh={vi.fn()} />)
  await user.click(screen.getByRole('button', { name: 'Show saved history' }))

  const trigger = await screen.findByRole('button', { name: 'Delete assessment' })
  trigger.focus()
  await user.keyboard('{Enter}')
  expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Cancel' }))
  await user.keyboard('{Enter}')
  expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Delete assessment' }))
  expect(fetch).toHaveBeenCalledTimes(2)

  await user.keyboard('{Enter}{Tab}{Enter}')
  await screen.findByText('No saved assessments match these filters.')
  expect(document.activeElement).toBe(screen.getByRole('heading', { name: 'Saved history' }))
  expect(fetch).toHaveBeenCalledTimes(3)
})
