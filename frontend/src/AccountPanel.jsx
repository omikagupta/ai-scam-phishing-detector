import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { ApiError } from './api.js'
import './accounts.css'

const EMPTY = { q: '', kind: '', band: '' }
const errors = { 401: 'Sign in or check your credentials.', 403: 'This request was denied.',
  409: 'That username is unavailable.', 422: 'Check the form and try again.',
  429: 'Too many requests. Try again later.', 503: 'Account storage is temporarily unavailable.' }

async function accountRequest(path, payload, csrf, signal) {
  const response = await fetch('/api/v1/account/' + path, {
    credentials: 'same-origin', cache: 'no-store', redirect: 'error',
    signal: signal || AbortSignal.timeout(6500),
    ...(payload === undefined ? {} : { method: 'POST', body: JSON.stringify(payload),
      headers: { 'Content-Type': 'application/json', ...(csrf ? { 'X-CSRF-Token': csrf } : {}) } }),
  })
  if (!response.ok) throw new ApiError(response.status, errors[response.status] ?? 'The request failed.')
  return response.status === 204 ? undefined : response.json()
}

function History({ session, revision, refresh, expire }) {
  const [criteria, setCriteria] = useState(EMPTY)
  const [query, setQuery] = useState(EMPTY)
  const [results, setResults] = useState([])
  const [message, setMessage] = useState('')
  const [loading, setLoading] = useState(true)
  const [mutating, setMutating] = useState(false)
  const [confirmation, setConfirmation] = useState(null)
  const headingRef = useRef(null)
  const returnButton = useRef(null)
  const focusAfterConfirmation = useRef(null)

  useLayoutEffect(() => {
    const target = focusAfterConfirmation.current
    if (!target) return
    focusAfterConfirmation.current = null
    if (document.activeElement === document.body) {
      (target !== 'heading' ? returnButton.current ?? headingRef.current : headingRef.current)?.focus()
    }
  }, [confirmation, results])
  useEffect(() => {
    let active = true
    const controller = new AbortController()
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(6500)])
    const params = new URLSearchParams(Object.entries(query).filter(([, value]) => value))
    accountRequest('history?' + params, undefined, undefined, signal).then(rows => {
      if (active) {
        setResults(rows)
        setMessage('')
      }
    }).catch(error => {
      if (active && error.status === 401) expire()
      else if (active) {
        setResults([])
        setMessage('Saved history is unavailable. Check your session and try again.')
      }
    }).finally(() => { if (active) setLoading(false) })
    return () => { active = false; controller.abort() }
  }, [session, query, revision, expire])

  async function remove(path, payload) {
    if (mutating) return
    setMutating(true)
    try {
      await accountRequest(path, payload, session.csrf)
      if (payload.id) focusAfterConfirmation.current = 'heading'
      setResults(previous => payload.id ? previous.filter(row => row.id !== payload.id) : [])
      setConfirmation(null)
      refresh()
    } catch (error) {
      if (error.status === 401) expire()
      else setMessage(error.message)
    } finally {
      setMutating(false)
    }
  }

  return <section className="account-history" aria-label="Saved history">
    <h3 ref={headingRef} tabIndex={-1}>Saved history</h3>
    <p>Search saved metadata by type, risk band, or ruleset. Records expire after 30 days.</p>
    <form className="account-fields" onSubmit={event => {
      event.preventDefault()
      setLoading(true)
      setQuery({ ...criteria })
    }}>
      <label>Search metadata <input maxLength={32} value={criteria.q}
        onChange={event => setCriteria({ ...criteria, q: event.target.value })} /></label>
      <label>Type <select value={criteria.kind} onChange={event => setCriteria({ ...criteria, kind: event.target.value })}>
        <option value="">All types</option><option value="text">Message</option><option value="url">URL</option>
      </select></label>
      <label>Risk band <select value={criteria.band} onChange={event => setCriteria({ ...criteria, band: event.target.value })}>
        <option value="">All bands</option><option value="low">Low</option><option value="review">Review</option><option value="high">High</option>
      </select></label>
      <button type="submit" className="button">Search history</button>
    </form>
    <p role="status">{message || (loading ? 'Loading saved history…' : results.length ? `${results.length} matching assessments` : 'No saved assessments match these filters.')}</p>
    {results.length > 0 && <ul>{results.map(row => <li key={row.id}>
      <span>{row.kind === 'text' ? 'Message' : 'URL'} · {row.band} · {row.version} · <time dateTime={row.created_at}>
        {new Date(row.created_at).toLocaleString()}</time></span>
      {confirmation === row.id ? <div className="account-actions">
        <button type="button" className="button" autoFocus disabled={mutating} onClick={() => {
          focusAfterConfirmation.current = row.id
          setConfirmation(null)
        }}>Cancel</button>
        <button type="button" className="button danger" disabled={mutating}
          onClick={() => remove('history/delete', { id: row.id })}>Confirm deletion</button>
      </div> : <button type="button" className="button" disabled={mutating}
        ref={element => {
          if (element && focusAfterConfirmation.current === row.id) returnButton.current = element
        }} onClick={() => {
          returnButton.current = null
          setConfirmation(row.id)
        }}>Delete assessment</button>}
    </li>)}</ul>}
    <details>
      <summary>Clear all saved history</summary>
      <p>This removes all entries, including those outside the current filters.</p>
      <button type="button" className="button danger" disabled={mutating} onClick={() => remove('history/clear', {})}>
        Permanently clear history
      </button>
    </details>
  </section>
}

export default function AccountPanel({ session, setSession, revision, refresh }) {
  const [openHistory, setOpenHistory] = useState(false)
  const [action, setAction] = useState('login')
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)
  const expire = useCallback(() => {
    setSession({ available: true, account: null })
    setOpenHistory(false)
    setStatus('Your session has ended. Sign in again to use saved history.')
  }, [setSession])
  useEffect(() => {
    let mounted = true
    accountRequest('session').then(state => { if (mounted) setSession(state) })
      .catch(() => { if (mounted) setStatus('Account service unavailable.') })
    return () => { mounted = false }
  }, [setSession])

  async function submit(path, fields, form) {
    if (busy) return
    setBusy(true)
    setStatus('')
    try {
      const state = await accountRequest(path, fields, session?.csrf)
      form?.reset()
      if (path === 'register') {
        setAction('login')
        setStatus('Account created. Sign in with your username and password.')
      } else if (path === 'login') {
        setSession(state)
        setStatus('Signed in.')
      } else {
        setSession({ available: true, account: null })
        setOpenHistory(false)
        setStatus(path === 'delete' ? 'Account and saved history deleted.' : 'Signed out.')
      }
    } catch (error) {
      if (path === 'logout' && error.status === 401) {
        expire()
      } else {
        setStatus(error.message)
      }
    } finally {
      setBusy(false)
    }
  }

  if (session?.available === false) return <p>Accounts are unavailable in this installation.</p>
  return <section id="account" className="account-panel" aria-labelledby="account-heading">
    <h2 id="account-heading">Account and saved history</h2>
    {!session?.account ? <>
      <p>Sign in to save assessment metadata when you choose. Message and URL analysis also work anonymously.</p>
      <div className="account-actions">
        <button type="button" className="button" aria-pressed={action === 'login'} onClick={() => setAction('login')} disabled={busy}>Sign in</button>
        <button type="button" className="button" aria-pressed={action === 'register'} onClick={() => setAction('register')} disabled={busy}>Create account</button>
      </div>
      <form key={action} className="account-fields" onSubmit={event => {
        event.preventDefault()
        const form = event.currentTarget
        submit(action, Object.fromEntries(new FormData(form)), form)
      }}>
        <label>Username <input name="username" autoComplete="username" required minLength={3}
          maxLength={32} pattern="[A-Za-z0-9_\\-]{3,32}" /></label>
        <label>Password <input name="password" type="password" required maxLength={128}
          minLength={action === 'register' ? 12 : 1}
          autoComplete={action === 'register' ? 'new-password' : 'current-password'} /></label>
        <button type="submit" className="primary" disabled={busy || !session?.available}>
          {action === 'register' ? 'Register' : 'Log in'}
        </button>
      </form>
    </> : <>
      <p>Signed in as <strong>{session.account}</strong>.</p>
      <div className="account-actions">
        <button type="button" className="button" onClick={() => setOpenHistory(!openHistory)}
          aria-expanded={openHistory}>{openHistory ? 'Hide history' : 'Show saved history'}</button>
        <button type="button" className="button" disabled={busy} onClick={() => submit('logout', {})}>Log out</button>
      </div>
      {openHistory && <History session={session} revision={revision} refresh={refresh} expire={expire} />}
      <details>
        <summary>Delete your account</summary>
        <p>This permanently deletes the account, all its sessions, and saved history.</p>
        <form className="account-fields" onSubmit={event => {
          event.preventDefault()
          const form = event.currentTarget
          submit('delete', { password: new FormData(form).get('password') }, form)
        }}>
          <label>Confirm your password <input name="password" type="password" required maxLength={128} autoComplete="current-password" /></label>
          <button type="submit" className="button danger" disabled={busy}>Permanently delete account</button>
        </form>
      </details>
    </>}
    <p role="status">{status}</p>
  </section>
}
