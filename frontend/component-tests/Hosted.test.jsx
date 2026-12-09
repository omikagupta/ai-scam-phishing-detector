// @vitest-environment jsdom
import { expect, test, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

test('hosted scanner omits account and feedback controls and sends no credentials', async () => {
  vi.stubEnv('VITE_SIGNAL_API_ORIGIN', 'https://signal-check-api.vercel.app')
  const fetch = vi.fn().mockResolvedValue(Response.json({
    analysis_id: 'demo', risk_band: 'low', model_version: 'rules-v1', indicators: [], limitations: [],
  }))
  vi.stubGlobal('fetch', fetch)
  try {
    const { default: App } = await import('../src/App.jsx')
    window.history.replaceState(null, '', '/scan')
    render(<App />)
    expect(screen.queryByText('Account and saved history')).toBeNull()
    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: 'Use example' }))
    await user.click(screen.getByRole('button', { name: 'Analyze message' }))
    await screen.findByText('Few visible signals')
    expect(screen.queryByText('Report an incorrect assessment')).toBeNull()
    expect(fetch).toHaveBeenCalledWith('https://signal-check-api.vercel.app/api/v1/analyze/text',
      expect.objectContaining({ credentials: 'omit', redirect: 'error' }))
  } finally {
    cleanup()
    vi.unstubAllGlobals()
    vi.unstubAllEnvs()
  }
})
