import { useCallback, useEffect, useRef, useState } from 'react'
import { analyze, ApiError, hostedDemo, report } from './api.js'
import AccountPanel from './AccountPanel.jsx'
import './App.css'

const publicDemo = hostedDemo || import.meta.env.VITE_PUBLIC_DEMO === '1'

const modes = {
  text: { name: 'Message', action: 'Analyze message', label: 'Suspicious message', limit: 8000,
    hint: 'Paste the wording from an email, text, or chat. Remove passwords, codes, and personal details.',
    placeholder: 'Paste the message you want to check…',
    example: 'Final warning: verify your account immediately and send your code.' },
  url: { name: 'URL', action: 'Analyze URL', label: 'Suspicious URL', limit: 2048,
    hint: 'Paste a web address as plain text. It stays inactive and is never opened.',
    placeholder: 'Paste a URL or domain…',
    example: 'http://support.example@billing.example:8080/' },
}

const bands = {
  low: { title: 'Few visible signals', summary: 'Few patterns in the current rules matched. This does not establish that the item is safe.' },
  review: { title: 'Review recommended', summary: 'One or more patterns deserve a closer look before you respond.' },
  high: { title: 'Strong warning signals', summary: 'The patterns in this input warrant extra caution. Pause before replying, opening a link, or sharing information.' },
}

const signalLabels = {
  urgency: 'Time pressure', impersonation: 'Claimed authority', payment: 'Payment request',
  credentials: 'Account or credential request', link_prompt: 'Link prompt',
  international_domain: 'Internationalized domain', short_link: 'Shortened link',
  deep_domain: 'Nested domain labels', ip_address: 'Numeric host', url_userinfo: 'Misleading address structure',
  plain_http: 'Unencrypted address', unusual_port: 'Nonstandard port',
}

function Feedback({ id }) {
  const [status, setStatus] = useState('')
  const [closed, setClosed] = useState(false)
  const [pending, setPending] = useState(false)
  async function submit(event) {
    event.preventDefault()
    if (pending) return
    const reason = new FormData(event.currentTarget).get('reason')
    setPending(true)
    try {
      await report(id, reason)
      setStatus('Feedback submitted.')
      setClosed(true)
    } catch (error) {
      if (error instanceof ApiError && [404, 409].includes(error.status)) {
        setClosed(true)
        setStatus(error.status === 404 ? 'This assessment expired. Run a new analysis to leave feedback.' :
          'Feedback was already submitted for this assessment.')
      } else {
        setStatus('Feedback could not be sent. Please retry.')
      }
    } finally {
      setPending(false)
    }
  }
  return <details className="feedback-box">
    <summary>Report an incorrect assessment</summary>
    {!closed && <form className="feedback" onSubmit={submit}>
      <label>Reason <select name="reason">
        <option value="risk_too_low">Risk band too low</option>
        <option value="risk_too_high">Risk band too high</option>
        <option value="unclear">Explanation unclear</option>
      </select></label>
      <label className="check"><input type="checkbox" required /> I agree to send the reason and analysis ID. My input is excluded.</label>
      <button className="button" type="submit" disabled={pending}>{pending ? 'Sending…' : 'Send feedback'}</button>
    </form>}
    <div className="feedback-status" role="status">{status}</div>
  </details>
}

function Assessment({ result, mode, pending, headingRef }) {
  const band = result && bands[result.risk_band]
  return <section className="panel assessment" id="assessment" aria-label="Assessment" aria-busy={pending}>
    <div className="panel-head">
      <h2 ref={headingRef} tabIndex={-1}>Assessment</h2>
      <span className="method">Rule-based</span>
    </div>
    {band ? <>
      <div className={'verdict ' + result.risk_band}>
        <h3><span className="band-dot" aria-hidden="true" />{band.title}</h3>
        <p>{band.summary}</p>
      </div>
      <div className="advice">
        <h3>What to do next</h3>
        <p>{mode === 'url'
          ? 'If the address is unexpected, open the organization’s known website separately. Use contact details you already trust.'
          : 'Confirm the request through a channel you already trust. Keep payments, passwords, and one-time codes private.'}</p>
      </div>
      <h3 className="section-title">What matched</h3>
      {result.indicators.length ? <ul className="signals">{result.indicators.map(item =>
        <li key={item.code}>
          <strong>{Object.hasOwn(signalLabels, item.code) ? signalLabels[item.code] : 'Warning signal'}</strong>
          <p>{item.explanation}</p>
        </li>)}</ul> :
        <p className="muted">No configured signal matched this input.</p>}
      <details className="method-details">
        <summary>How to interpret this result</summary>
        <p>Ruleset <code>{result.model_version}</code>. Risk bands describe matched patterns. They do not measure the probability of fraud.</p>
        <ul>{result.limitations.map(item => <li key={item}>{item}</li>)}</ul>
      </details>
      {!hostedDemo && <Feedback key={result.analysis_id} id={result.analysis_id} />}
    </> : <div className="empty">
      <h3>{pending ? 'Checking visible signals…' : 'Start with a message or URL'}</h3>
      <p>{pending ? 'Your assessment will appear here.' : 'The assessment explains which warning signs matched and suggests a next step.'}</p>
    </div>}
  </section>
}

function App() {
  const [mode, setMode] = useState('text')
  const [drafts, setDrafts] = useState({ text: '', url: '' })
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  const [keepHistory, setKeepHistory] = useState(false)
  const [history, setHistory] = useState([])
  const [accountOpened, setAccountOpened] = useState(false)
  const [accountVisited, setAccountVisited] = useState(false)
  const [session, setSession] = useState(null)
  const [saveNext, setSaveNext] = useState(false)
  const [historyRevision, setHistoryRevision] = useState(0)
  const changeSession = useCallback(next => {
    setSaveNext(false)
    setSession(next)
  }, [])
  const formRef = useRef(null)
  const draftRef = useRef(null)
  const headingRef = useRef(null)
  const config = modes[mode]
  const input = drafts[mode]

  useEffect(() => {
    if (result && (document.activeElement === document.body || formRef.current?.contains(document.activeElement))) {
      headingRef.current?.focus()
    }
  }, [result])

  function changeMode(next) {
    if (next === mode) return
    setMode(next)
    setSaveNext(false)
    setResult(null)
    setError('')
  }

  function changeDraft(value) {
    setDrafts(previous => ({ ...previous, [mode]: value }))
    setSaveNext(false)
    setResult(null)
    setError('')
  }

  function loadDraft(value) {
    changeDraft(value)
    draftRef.current?.focus()
  }

  async function submit(event) {
    event.preventDefault()
    if (pending) return
    const value = mode === 'text' ? input.trim() : input
    if (!value.trim() || value.length > config.limit) {
      setError('Enter content within the character limit.')
      return
    }
    setPending(true)
    setError('')
    setResult(null)
    try {
      const saveCsrf = saveNext && session?.account ? session.csrf : undefined
      const assessment = await analyze(mode, value, saveCsrf)
      if (saveCsrf) {
        setSaveNext(false)
        setHistoryRevision(previous => previous + 1)
      }
      setResult(assessment)
      if (keepHistory) {
        setHistory(previous => [{ id: assessment.analysis_id, mode, band: assessment.risk_band },
          ...previous].slice(0, 20))
      }
    } catch (cause) {
      if (cause instanceof ApiError && saveNext && [401, 403].includes(cause.status)) {
        setSaveNext(false)
        if (cause.status === 401) changeSession({ available: true, account: null })
      }
      setError(cause instanceof ApiError ? cause.message : 'Analysis failed. Try again.')
    } finally {
      setPending(false)
    }
  }

  return <>
    <a className="skip" href="#workspace">Skip to analysis</a>
    <header className="masthead">
      <div className="shell top">
        <a className="brand" href="#"><span className="mark" aria-hidden="true"><i /><i /><i /></span> Signal Check</a>
        <nav className="top-nav" aria-label="Main">
{!publicDemo && <a className="nav-link" href="#account-section" onClick={() => setAccountOpened(true)}>Account</a>}
          <a className="nav-link" href="#privacy">Privacy &amp; limitations</a>
        </nav>
      </div>
    </header>
    <main className="shell">
      <section className="intro">
        <p className="eyebrow">Message &amp; URL screening</p>
        <h1>Check before you trust<span>.</span></h1>
        <p className="intro-copy">Spot warning signs in an unexpected message or link before you respond.</p>
        <p className="boundary"><span aria-hidden="true" /> Links stay inactive. A low risk band cannot establish safety.</p>
      </section>
      <div className="workspace" id="workspace" tabIndex={-1}>
        <section className="panel input-panel">
          <div className="panel-head"><h2>Analyze an item</h2></div>
          <div className="switch" role="group" aria-label="Analysis type">
            {Object.entries(modes).map(([key, option]) => <button key={key} type="button"
              aria-pressed={mode === key} disabled={pending}
              onClick={() => changeMode(key)}>{option.name}</button>)}
          </div>
          <form ref={formRef} onSubmit={submit}>
            <label htmlFor="submission">{config.label}</label>
            <p className="hint" id="submission-hint">{config.hint}</p>
            <textarea ref={draftRef} id="submission" rows={mode === 'text' ? 5 : 3} disabled={pending} required
              className={mode === 'url' ? 'url-input' : undefined} dir={mode === 'url' ? 'ltr' : 'auto'}
              value={input} maxLength={config.limit} spellCheck={false} autoComplete="off"
              autoCapitalize="off" autoCorrect="off"
              aria-describedby={error ? 'submission-hint submission-count submission-error' : 'submission-hint submission-count'}
              placeholder={config.placeholder}
              onChange={event => changeDraft(event.target.value)} />
            <div className="form-meta">
              <div className="draft-actions">
                <button className="button secondary" type="button" disabled={pending}
                  onClick={() => loadDraft(config.example)}>Use example</button>
                {input && <button className="button quiet" type="button" disabled={pending}
                  onClick={() => loadDraft('')}>Clear draft</button>}
              </div>
              <span id="submission-count">{input.length.toLocaleString()} / {config.limit.toLocaleString()} characters</span>
            </div>
            {error && <p className="error" id="submission-error" role="alert">{error}</p>}
            {session?.account && <label className="check save-consent">
              <input type="checkbox" checked={saveNext} disabled={pending}
                onChange={event => setSaveNext(event.target.checked)} />
              Save this assessment’s type and risk band to my account
            </label>}
            <button className="primary" type="submit" disabled={pending}>
              {pending ? 'Analyzing…' : error ? 'Retry analysis' : config.action}
              <span aria-hidden="true">→</span>
            </button>
          </form>
          <p className="note">The service processes submissions without storing their content.</p>
        </section>
        <div className="visually-hidden" role="status">
          {pending ? 'Checking visible signals.' : result ? `Assessment ready. ${bands[result.risk_band].title}.` : ''}
        </div>
        <Assessment result={result} mode={mode} pending={pending} headingRef={headingRef} />
      </div>
      {hostedDemo ? <p className="panel account-disclosure">This demo screens anonymously. <a href="https://github.com/omikagupta/ai-scam-phishing-detector#run-locally">Run Signal Check locally</a> for accounts, saved history and feedback.</p> : <details className="panel account-disclosure" id="account-section" open={accountOpened} onToggle={event => {
        setAccountOpened(event.currentTarget.open)
        if (event.currentTarget.open) setAccountVisited(true)
      }}>
        <summary>Account and saved history</summary>
        {accountVisited && <AccountPanel session={session} setSession={changeSession}
          revision={historyRevision} refresh={() => setHistoryRevision(value => value + 1)} />}
      </details>}
      <section className="panel privacy" id="privacy">
        <div>
          <h2>Privacy &amp; limitations</h2>
          <p>Rules mainly cover English phrases. They can miss scams in unfamiliar languages, and legitimate messages can match a warning pattern. They cannot verify senders or destinations.{!hostedDemo && ' Anonymous feedback uses a random assessment ID eligible for up to 15 minutes. It sends the chosen reason without your draft.'}</p>
        </div>
        <div className="history">
          <h3>Session history</h3>
          <label className="check"><input type="checkbox" checked={keepHistory} disabled={pending}
            onChange={event => {
              setKeepHistory(event.target.checked)
              if (!event.target.checked) setHistory([])
            }} /> Keep result bands in this tab</label>
          <p className="note">History stores the type and risk band until you reload or close this tab.</p>
          {keepHistory && <>
            <button type="button" className="button secondary" disabled={pending || !history.length}
              onClick={() => setHistory([])}>Clear history</button>
            {history.length ? <ul>{history.map(item =>
              <li key={item.id}>{modes[item.mode].name} · {bands[item.band].title}</li>)}</ul> :
              <p role="status">No assessments saved in this tab.</p>}
          </>}
        </div>
      </section>
    </main>
  </>
}

export default App
