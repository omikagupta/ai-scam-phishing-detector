/**
 * @typedef {{code: string, explanation: string, weight: number}} Indicator
 * @typedef {{analysis_id: string, risk_band: 'low'|'review'|'high', indicators: Indicator[],
 * model_version: string, limitations: string[]}} Assessment
 */

/** @param {string} path @param {Record<string, string|boolean>} payload */
async function post(path, payload) {
  const response = await fetch('/api/v1/' + path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal: AbortSignal.timeout(6500),
  })
  if (!response.ok) {
    const error = await response.json().catch(() => null)
    throw new Error(typeof error?.detail === 'string' ? error.detail : 'The service is unavailable.')
  }
  return response
}

/** @param {'text'|'url'} mode @param {string} value @returns {Promise<Assessment>} */
export async function analyze(mode, value) {
  return (await post('analyze/' + mode, { [mode]: value })).json()
}

/** @param {string} analysisId @param {string} reason */
export async function report(analysisId, reason) {
  await post('feedback', { analysis_id: analysisId, reason, consent: true })
}
