import { useState } from 'react'
import { analyze, ApiError, report } from './api.js'
import './App.css'

const modes = {
  text: { name: 'Message', label: 'Suspicious message', limit: 8000,
    example: 'Final warning: verify your account immediately and send your code.' },
  url: { name: 'URL', label: 'Suspicious URL', limit: 2048,
    example: 'http://support.example@billing.example:8080/' },
}
const bands = { low: 'Few visible signals', review: 'Review recommended', high: 'Strong warning signals' }

function Feedback({ id }) {
  const [status, setStatus] = useState('')
  const [closed, setClosed] = useState(false)
  const [pending, setPending] = useState(false)
  async function submit(event) {
    event.preventDefault()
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
  return <details>
    <summary>Report an incorrect assessment</summary>
    {!closed && <form className="feedback" onSubmit={submit}>
      <label>Reason <select name="reason">
        <option value="risk_too_low">Risk band too low</option>
        <option value="risk_too_high">Risk band too high</option>
        <option value="unclear">Explanation unclear</option>
      </select></label>
      <label><input type="checkbox" required /> I agree to send the reason and analysis ID. My input is excluded.</label>
      <button type="submit" disabled={pending}>Send feedback</button>
    </form>}
    <p role="status">{status}</p>
  </details>
}

function App() {
  const [mode, setMode] = useState('text')
  const [drafts, setDrafts] = useState({ text: '', url: '' })
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  const [keepHistory, setKeepHistory] = useState(false)
  const [history, setHistory] = useState([])
  const config = modes[mode]
  const input = drafts[mode]

  function changeMode(next) {
    if (next === mode) return
    setMode(next)
    setResult(null)
    setError('')
  }

  function changeDraft(value) {
    setDrafts({ ...drafts, [mode]: value })
    setResult(null)
    setError('')
  }

  async function submit(event) {
    event.preventDefault()
    const value = mode === 'text' ? input.trim() : input
    if (!value.trim() || value.length > config.limit) {
      setError('Enter content within the character limit.')
      return
    }
    setPending(true)
    setError('')
    setResult(null)
    try {
      const assessment = await analyze(mode, value)
      setResult(assessment)
      if (keepHistory) {
        setHistory(previous => [{ id: assessment.analysis_id, mode, band: assessment.risk_band },
          ...previous].slice(0, 20))
      }
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : 'Analysis failed. Try again.')
    } finally {
      setPending(false)
    }
  }

  return <>
    <header className="top"><div className="brand"><span aria-hidden="true">◎</span> Signal Check</div>
      <a href="#privacy">Privacy &amp; limitations</a></header>
    <main>
      <section className="intro">
        <p className="eyebrow">SCAM &amp; PHISHING DETECTOR</p>
        <h1>Check before you trust.</h1>
        <p>Look for warning signs in an unexpected message or link before you respond.</p>
      </section>
      <div className="workspace">
        <section className="panel">
          <h2>Analyze an item</h2>
          <div className="switch" role="group" aria-label="Analysis type">
            {Object.entries(modes).map(([key, option]) => <button key={key} type="button"
              aria-pressed={mode === key} disabled={pending}
              onClick={() => changeMode(key)}>{option.name}</button>)}
          </div>
          <form onSubmit={submit}>
            <label htmlFor="submission">{config.label}</label>
            <textarea id="submission" rows={mode === 'text' ? 7 : 3} disabled={pending} required
              value={input} maxLength={config.limit} spellCheck={false} autoComplete="off"
              aria-describedby={error ? 'submission-count submission-error' : 'submission-count'}
              placeholder={mode === 'text' ? 'Paste an email, SMS, or chat message' : 'Paste a URL or domain'}
              onChange={event => changeDraft(event.target.value)} />
            <div className="form-meta">
              <button className="secondary" type="button" disabled={pending}
                onClick={() => changeDraft(config.example)}>Use example</button>
              <span id="submission-count">{input.length.toLocaleString()} / {config.limit.toLocaleString()}</span>
            </div>
            {error && <p className="error" id="submission-error" role="alert">{error}</p>}
            <button className="primary" type="submit" disabled={pending}>
              {pending ? 'Analyzing…' : error ? 'Retry analysis' : 'Analyze ' + config.name.toLowerCase()}
            </button>
          </form>
          <p className="note">Links are inspected as text. Submitted items are processed without persistent storage.</p>
        </section>
        <section className="panel result" aria-busy={pending} aria-label="Assessment">
          <h2>Assessment</h2>
          <div aria-live="polite">
            {pending ? <div className="loading" role="status">Checking visible signals…</div> :
              result ? <>
                <p className={'band ' + result.risk_band}>{bands[result.risk_band]}</p>
                <p className="note">Rule-based assessment · {result.model_version}</p>
                {result.indicators.length ? <ul className="signals">{result.indicators.map(item =>
                  <li key={item.code}>{item.explanation} <span>+{item.weight}</span></li>)}</ul>
                  : <p>No configured signal matched. Verify unexpected requests independently.</p>}
                <h3>What to do next</h3>
                <p>Contact the sender through a channel you already trust. Keep payment details, passwords, and one-time codes private.</p>
                <ul className="limitations">{result.limitations.map(item => <li key={item}>{item}</li>)}</ul>
              </> : <p className="empty">Your assessment will appear here after you analyze an item.</p>}
          </div>
          {result && <Feedback key={result.analysis_id} id={result.analysis_id} />}
        </section>
      </div>
      <section className="panel privacy" id="privacy">
        <h2>Privacy &amp; limitations</h2>
        <p>Rules check visible patterns and mainly cover English phrases. Every assessment is uncertain. The service keeps the random assessment ID in memory for up to 15 minutes to accept feedback once. It keeps category counts without retaining submitted content.</p>
        <label><input type="checkbox" checked={keepHistory} disabled={pending}
          onChange={event => {
            setKeepHistory(event.target.checked)
            if (!event.target.checked) setHistory([])
          }} /> Keep result bands in this tab until I reload or close it</label>
        {keepHistory && <>
          <button type="button" className="secondary clear" disabled={pending || !history.length}
            onClick={() => setHistory([])}>Clear history</button>
          {history.length ? <ul>{history.map(item =>
            <li key={item.id}>{modes[item.mode].name} · {bands[item.band]}</li>)}</ul> :
            <p>No assessments saved in this tab.</p>}
        </>}
      </section>
    </main>
  </>
}

export default App
