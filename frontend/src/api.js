/// <reference types="vite/client" />

export const hostedDemo = Boolean(import.meta.env.VITE_SIGNAL_API_ORIGIN)
const apiOrigin = import.meta.env.VITE_SIGNAL_API_ORIGIN || ''

/**
 * @typedef {{code: string, explanation: string, weight: number}} Indicator
 * @typedef {{analysis_id: string, risk_band: 'low'|'review'|'high', indicators: Indicator[],
 * model_version: string, limitations: string[]}} Assessment
 */

export class ApiError extends Error {
  /** @param {number} status @param {string} message */
  constructor(status, message) {
    super(message)
    this.status = status
  }
}

/** @param {string} path @param {Record<string, string|boolean>} payload @param {string} [saveCsrf] */
async function post(path, payload, saveCsrf) {
  if (hostedDemo && !/^https:\/\/[a-z0-9-]+\.vercel\.app$/.test(apiOrigin)) {
    throw new ApiError(0, 'The hosted API address is invalid.')
  }
  let response
  try {
    response = await fetch(apiOrigin + '/api/v1/' + path, {
      method: 'POST',
      credentials: hostedDemo ? 'omit' : 'same-origin',
      headers: { 'Content-Type': 'application/json',
        ...(saveCsrf ? { 'X-Save-Assessment': '1', 'X-CSRF-Token': saveCsrf } : {}) },
      body: JSON.stringify(payload),
      signal: AbortSignal.timeout(6500),
      redirect: 'error',
      cache: 'no-store',
    })
  } catch (error) {
    const timedOut = error instanceof Error && error.name === 'TimeoutError'
    throw new ApiError(0, timedOut ? 'The request timed out. Try again.' :
      'Could not reach the service. Check your connection and try again.')
  }
  if (!response.ok) {
    const messages = new Map([
      [401, 'Your account session has ended. Sign in again or analyze without saving.'],
      [403, 'Saving was denied. Reopen your account session or analyze without saving.'],
      [413, 'This item exceeds the request size limit.'],
      [422, 'Check the input and try again. For a link, enter an HTTP or HTTPS URL or domain.'],
      [429, 'Too many requests. Wait a minute and try again.'],
      [503, 'The service is busy. Try again shortly.'],
      [504, 'The request timed out. Try again.'],
    ])
    throw new ApiError(response.status, messages.get(response.status) ?? 'The service is unavailable.')
  }
  return response
}

/** @param {'text'|'url'} mode @param {string} value @param {string} [saveCsrf] @returns {Promise<Assessment>} */
export async function analyze(mode, value, saveCsrf) {
  const response = await post('analyze/' + mode, { [mode]: value }, saveCsrf)
  const result = await response.json().catch(() => null)
  if (!result || typeof result.analysis_id !== 'string' ||
      !['low', 'review', 'high'].includes(result.risk_band) ||
      typeof result.model_version !== 'string' ||
      !Array.isArray(result.indicators) ||
      !/** @type {unknown[]} */ (result.indicators).every(item => item !== null &&
        typeof item === 'object' && 'code' in item && typeof item.code === 'string' &&
        'explanation' in item && typeof item.explanation === 'string' &&
        'weight' in item && Number.isInteger(item.weight)) ||
      !Array.isArray(result.limitations) ||
      !/** @type {unknown[]} */ (result.limitations).every(item => typeof item === 'string')) {
    throw new ApiError(0, 'The service returned an invalid assessment. Try again.')
  }
  return result
}

/** @param {string} analysisId @param {string} reason */
export async function report(analysisId, reason) {
  const response = await post('feedback', { analysis_id: analysisId, reason, consent: true })
  if (response.status !== 204) throw new ApiError(0, 'Invalid feedback response.')
}


export async function checkService() {
  if (hostedDemo && !/^https:\/\/[a-z0-9-]+\.vercel\.app$/.test(apiOrigin)) throw new Error('Invalid API origin')
  const response = await fetch(apiOrigin + '/health/ready', {
    credentials: hostedDemo ? 'omit' : 'same-origin', redirect: 'error', cache: 'no-store',
    signal: AbortSignal.timeout(6500),
  })
  if (!response.ok || (await response.json()).status !== 'ready') throw new Error('Service not ready')
}
