import { useCallback, useEffect, useRef, useState } from 'react'
import { analyze, ApiError, hostedDemo, report } from './api.js'
import { Page } from './Pages.jsx'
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

const recommendations = {
  url: 'If the address is unexpected, open the organization’s known website separately. Use contact details you already trust.',
  text: 'Confirm the request through a channel you already trust. Keep payments, passwords, and one-time codes private.',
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
        <p>{recommendations[mode]}</p>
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
      <ReportActions key={'report-' + result.analysis_id} result={result} mode={mode} />
      {!hostedDemo && <Feedback key={result.analysis_id} id={result.analysis_id} />}
    </> : <div className="empty">
      <h3>{pending ? 'Checking visible signals…' : 'Start with a message or URL'}</h3>
      <p>{pending ? 'Your assessment will appear here.' : 'The assessment explains which warning signs matched and suggests a next step.'}</p>
    </div>}
  </section>
}

const navigation = { '/': 'Home', '/scan': 'Scanner', '/threats': 'Threat library', '/safety': 'Safety centre',
  '/history': 'Session history', '/how-it-works': 'How it works', '/about': 'About' }

function Link({ to, children, className, current }) {
  return <a href={to} className={className} aria-current={current ? 'page' : undefined} onClick={event => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
    event.preventDefault()
    navigate(to)
  }}>{children}</a>
}

function navigate(path) {
  if (window.location.pathname !== path) {
    window.history.pushState(null, '', path)
    window.dispatchEvent(new PopStateEvent('popstate'))
  }
}

function SessionHistory({ enabled, entries, pending, toggle, clear }) {
  const [type, setType] = useState('')
  const [band, setBand] = useState('')
  const rows = entries.filter(row => (!type || type === row.mode) && (!band || band === row.band))
  return <>
    <header className="page-heading"><h1>Session history</h1><p>Keep assessment metadata in this tab. Reloading or closing it clears the list.</p></header>
    <section className="panel">
      <label className="check"><input type="checkbox" checked={enabled} disabled={pending}
        onChange={event => toggle(event.target.checked)} /> Keep result bands in this tab</label>
      {enabled ? <>
        <div className="filter-bar">
          <label>Type <select value={type} onChange={event => setType(event.target.value)}><option value="">All types</option><option value="text">Message</option><option value="url">URL</option></select></label>
          <label>Risk band <select value={band} onChange={event => setBand(event.target.value)}><option value="">All bands</option>
            {Object.keys(bands).map(key => <option key={key} value={key}>{bands[key].title}</option>)}</select></label>
        </div>
        <button type="button" className="button" disabled={pending || !entries.length} onClick={clear}>Clear history</button>
        {rows.length ? <ul className="signals">{rows.map(row => <li key={row.id}>
          {modes[row.mode].name} · {bands[row.band].title} · <time dateTime={row.at}>{new Date(row.at).toLocaleString()}</time>
        </li>)}</ul> : <p role="status">{entries.length ? 'No assessments match these filters.' : 'No assessments saved in this tab.'}</p>}
      </> : <p role="status">Session history is off.</p>}
    </section>
  </>
}

function ReportActions({ result, mode }) {
  const [status, setStatus] = useState('')
  function summary() {
    return ['Signal Check assessment', modes[mode].name, bands[result.risk_band].title,
      bands[result.risk_band].summary, recommendations[mode], ...result.indicators.map(item => item.explanation),
      `Ruleset: ${result.model_version}`, ...result.limitations].join('\n\n')
  }
  async function copy() {
    try {
      await navigator.clipboard.writeText(summary())
      setStatus('Assessment copied.')
    } catch {
      setStatus('Clipboard unavailable. Use Download summary instead.')
    }
  }
  function download() {
    const address = URL.createObjectURL(new Blob([summary()], { type: 'text/plain' }))
    const link = document.createElement('a')
    link.href = address
    link.download = 'signal-check-assessment.txt'
    link.click()
    setTimeout(() => URL.revokeObjectURL(address), 1000)
  }
  return <div className="report-actions">
    <button className="button" type="button" onClick={copy}>Copy assessment</button>
    <button className="button" type="button" onClick={download}>Download summary</button>
    <p role="status">{status}</p>
  </div>
}

function App() {
  const [path, setPath] = useState(window.location.pathname.replace(/\/$/, '') || '/')
  const [theme, setTheme] = useState(() => window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light')
  const mainRef = useRef(null)
  useEffect(() => {
    const update = () => {
      setPath(window.location.pathname.replace(/\/$/, '') || '/')
      window.scrollTo(0, 0)
      mainRef.current?.focus()
    }
    window.addEventListener('popstate', update)
    return () => window.removeEventListener('popstate', update)
  }, [])
  useEffect(() => {
    document.title = `${navigation[path] ?? (path === '/privacy' ? 'Privacy' : 'Page not found')} · Signal Check`
  }, [path])
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    return () => { delete document.documentElement.dataset.theme }
  }, [theme])
  function toggleTheme() {
    setTheme(current => current === 'dark' ? 'light' : 'dark')
  }
  function tryExample(item) {
    if (!pending) {
      const type = item.kind === 'URL' ? 'url' : 'text'
      setDrafts(previous => ({ ...previous, [type]: item.example }))
      setMode(type)
      setSaveNext(false)
      setResult(null)
      setError('')
    }
    navigate('/scan')
  }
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
        setHistory(previous => [{ id: assessment.analysis_id, mode, band: assessment.risk_band, at: new Date().toISOString() },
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
    <a className="skip" href={path === '/scan' ? '#workspace' : '#main'}>Skip to {path === '/scan' ? 'analysis' : 'content'}</a>
    <header className="masthead"><div className="shell top">
      <Link to="/" className="brand"><span className="mark" aria-hidden="true"><i /><i /><i /></span>Signal Check</Link>
      <nav className="top-nav" aria-label="Main">{Object.entries(navigation).map(([route, label]) =>
        <Link key={route} className="nav-link" to={route} current={route === path}>{label}</Link>)}</nav>
      <button className="button theme-control" type="button" onClick={toggleTheme}>{theme === 'dark' ? 'Light theme' : 'Dark theme'}</button>
    </div></header>
    <main className={path === '/scan' ? 'shell product-main scanner-page' : 'shell product-main'} id="main" tabIndex={-1} ref={mainRef}>
      {path === '/scan' ? <>
      <header className="page-heading"><h1>Scanner</h1><p>Inspect a message or link. A low risk band cannot establish safety.</p></header>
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
      {publicDemo ? <p className="panel account-disclosure">This demo screens anonymously. <a href="https://github.com/omikagupta/ai-scam-phishing-detector#run-locally">Run Signal Check locally</a> for accounts, saved history and feedback.</p> : <details className="panel account-disclosure" id="account-section" open={accountOpened} onToggle={event => {
        setAccountOpened(event.currentTarget.open)
        if (event.currentTarget.open) setAccountVisited(true)
      }}>
        <summary>Account and saved history</summary>
        {accountVisited && <AccountPanel session={session} setSession={changeSession}
          revision={historyRevision} refresh={() => setHistoryRevision(value => value + 1)} />}
      </details>}
      </> : path === '/history' ? <SessionHistory enabled={keepHistory} entries={history} pending={pending}
        toggle={value => { setKeepHistory(value); if (!value) setHistory([]) }}
        clear={() => setHistory([])} /> : <Page key={path} path={path} Link={Link} tryExample={tryExample} pending={pending} />}
    </main>
    <footer className="site-footer shell"><span>Signal Check</span><Link to="/privacy">Privacy &amp; limitations</Link><a href="https://github.com/omikagupta/ai-scam-phishing-detector">GitHub</a></footer>
  </>
}

export default App
