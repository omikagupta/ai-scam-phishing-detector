import { useState } from 'react'
import { checkService } from './api.js'

const repository = 'https://github.com/omikagupta/ai-scam-phishing-detector'
const threats = [
  { name: 'Phishing', kind: 'Message', advice: 'Open the organisation’s known website separately to check the claim.', example: 'Final warning: verify your account immediately using the link below.' },
  { name: 'Impersonation', kind: 'Message', advice: 'Call a number from an existing contact record before acting.', example: 'This is IT support. Confirm your account and send your one-time code.' },
  { name: 'Credential requests', kind: 'Message', advice: 'Keep passwords and one-time codes private.', example: 'Your account will be suspended. Reply with your password and verification code.' },
  { name: 'Payment scams', kind: 'Message', advice: 'Confirm new payment instructions using a separate, trusted channel.', example: 'Urgent: pay the outstanding invoice today using a gift card.' },
  { name: 'Misleading URLs', kind: 'URL', advice: 'Check the actual hostname. Text before @ may disguise it.', example: 'http://support.example@billing.example:8080/' },
  { name: 'Urgency', kind: 'Message', advice: 'Pause before responding to threats, deadlines or offers that demand immediate action.', example: 'Act now: final warning. Verify your account immediately.' },
]

function Header({ title, children }) {
  return <header className="page-heading"><h1>{title}</h1><p>{children}</p></header>
}

function Card({ title, children }) {
  return <section className="panel product-card"><h2>{title}</h2>{children}</section>
}

function Home({ Link }) {
  return <>
    <section className="product-hero">
      <div><p className="product-kicker">Message and URL screening</p><h1>Think before<br /> you <em>click.</em></h1>
        <p>Inspect an unexpected message or web address. See what raised a flag and what to verify before you respond.</p>
        <Link className="cta" to="/scan">Open scanner <span aria-hidden="true">↗</span></Link>
        <p className="hero-note">No account needed for screening. Links stay inactive.</p>
      </div>
      <aside className="sample" aria-label="Illustrative assessment">
        <div className="report-meta"><span>Illustrative assessment</span><span>Message</span></div>
        <h2>Strong warning signals</h2>
        <blockquote>“Final warning: send your verification code.”</blockquote>
        <dl className="report-findings">
          <div><dt>Time pressure</dt><dd>“Final warning” pushes for a quick response.</dd></div>
          <div><dt>Credential request</dt><dd>The sender asks for a verification code.</dd></div>
        </dl>
        <p className="report-next"><strong>Next step</strong> Verify the request through a trusted channel.</p>
      </aside>
    </section>
    <section className="product-section capability-section"><h2>Screen messages and addresses</h2><div className="product-grid">
      <Card title="Check a message"><p>Inspect email, SMS or chat wording for visible warning signs.</p></Card>
      <Card title="Inspect an address"><p>Read the structure of a link without contacting its destination.</p></Card>
      <Card title="Understand the result"><p>See matched patterns, limitations and a practical next step.</p></Card>
    </div></section>
    <section className="product-section process-section"><h2>From input to next step</h2>
      <ol className="steps"><li>Remove credentials and personal details, then paste the item.</li><li>Review the risk band and the evidence behind it.</li><li>Verify the request independently before taking action.</li></ol>
    </section>
    <section className="product-section split-info"><Card title="Your draft stays out of reports"><p>Reports contain derived findings. Optional tab history holds assessment metadata until you reload.</p><Link to="/privacy">Read the privacy details</Link></Card>
      <Card title="Recognise common tactics"><p>Explore impersonation, credential requests, payment scams and misleading links.</p><Link to="/threats">Browse the threat library</Link></Card></section>
    <section className="product-section faq"><h2>Frequently asked questions</h2>
      <details><summary>Does a low risk band mean it is safe?</summary><p>No. It means few configured rules matched. Verify unexpected requests independently.</p></details>
      <details><summary>Does the scanner visit a URL?</summary><p>It analyses the address as text. It does not open the destination or follow redirects.</p></details>
      <details><summary>Do I need an account?</summary><p>Anonymous screening works without an account. The complete Docker application also offers optional accounts and consented saved history.</p></details>
    </section>
    <section className="product-section final-cta"><h2>Have something to check?</h2><Link className="cta" to="/scan">Open scanner <span aria-hidden="true">→</span></Link></section>
  </>
}

function Library({ tryExample, pending }) {
  const [query, setQuery] = useState('')
  const [kind, setKind] = useState('')
  const items = threats.filter(item => (!kind || item.kind === kind) &&
    [item.name, item.advice, item.example].join(' ').toLowerCase().includes(query.trim().toLowerCase()))
  return <>
    <Header title="Threat library">Learn the tactics behind suspicious messages and addresses. Every example is synthetic.</Header>
    <div className="filter-bar"><label>Search threats <input type="search" value={query} onChange={event => setQuery(event.target.value)} /></label>
      <label>Example type <select value={kind} onChange={event => setKind(event.target.value)}><option value="">All types</option><option>Message</option><option>URL</option></select></label></div>
    <p className="filter-count" role="status">{items.length ? `${items.length} examples` : 'No examples match these filters.'}</p>
    <div className="product-grid threat-list">{items.map(item => <Card key={item.name} title={item.name}><p>{item.advice}</p>
      <blockquote>{item.example}</blockquote><button type="button" className="button" disabled={pending} onClick={() => tryExample(item)}>Try in Scanner</button></Card>)}</div>
  </>
}

function About() {
  const [status, setStatus] = useState('Not checked yet.')
  const [pending, setPending] = useState(false)
  const [checkedAt, setCheckedAt] = useState(null)
  async function refresh() {
    setPending(true)
    setStatus('Checking screening service…')
    try {
      await checkService()
      setStatus('Screening service responded ready.')
    } catch {
      setStatus('Service status unavailable. The service may be starting or the connection may be offline.')
    } finally {
      setCheckedAt(new Date())
      setPending(false)
    }
  }
  return <>
    <Header title="About Signal Check">A portfolio project exploring explainable scam screening, privacy-aware product design and recoverable account storage.</Header>
    <div className="split-info">
      <Card title="Technology"><p>React, Vite, FastAPI and Python. The full Docker stack also includes Nginx and PostgreSQL.</p><p><a href={repository}>GitHub repository</a> · <a href={repository + '/blob/main/docs/ML_EVALUATION.md'}>Research evidence</a></p></Card>
      <Card title="Service status"><p role="status">{status}</p>{checkedAt && <p className="note">Checked at {checkedAt.toLocaleTimeString()}</p>}<button type="button" className="button" disabled={pending} onClick={refresh}>Check service status</button></Card>
    </div>
  </>
}

export function Page({ path, Link, tryExample, pending }) {
  switch (path) {
    case '/': return <Home Link={Link} />
    case '/threats': return <Library tryExample={tryExample} pending={pending} />
    case '/about': return <About />
    case '/safety': return <>
      <Header title="Safety centre">Pause, verify and report through a channel you trust.</Header>
      <div className="product-grid">
        <Card title="Recognise manipulation"><p>Check who initiated contact and whether the request is unusual. Treat pressure, secrecy and changes to payment details as reasons to verify.</p></Card>
        <Card title="Protect your accounts"><p>Keep passwords and one-time codes private. If you shared a password, change it from a trusted device, review active sessions and enable multifactor authentication.</p></Card>
        <Card title="Respond to suspected fraud"><p>If you sent money, contact your bank or payment provider using its official contact details. Preserve relevant records for a report.</p></Card>
      </div>
      <section className="product-section"><h2>Official reporting resources</h2><ul>
        <li><a href="https://cybercrime.gov.in/">India · National Cyber Crime Reporting Portal</a></li>
        <li><a href="https://reportfraud.ftc.gov/">United States · FTC ReportFraud</a></li>
        <li><a href="https://www.ic3.gov/">United States · FBI Internet Crime Complaint Center</a></li>
      </ul></section>
    </>
    case '/how-it-works': return <>
      <Header title="How it works">An explainable rules pipeline processes text and address structure.</Header>
      <ol className="pipeline" aria-label="Hosted screening pipeline">{[
        ['Validate', 'The browser and API check format and size.'],
        ['Admit', 'HTTPS connects to the hosted API. Its firewall is required for shared admission control.'],
        ['Screen', 'Rules inspect visible message patterns or URL structure without visiting the destination.'],
        ['Explain', 'The API returns a risk band, matched indicators and limitations.'],
      ].map(([name, detail]) => <li key={name}><strong>{name}</strong><p>{detail}</p></li>)}</ol>
      <div className="split-info"><Card title="Anonymous hosted profile"><p>The Vercel profile uses exact-origin CORS and credential-free browser requests. Live firewall and client attribution require deployment verification.</p></Card>
        <Card title="Complete private application"><p>The Docker profile supports accounts, PostgreSQL history and isolated recovery. Experimental ML inference is disabled in both profiles.</p></Card></div>
    </>
    case '/privacy': return <>
      <Header title="Privacy and limitations">Remove credentials, one-time codes and identifying details before screening.</Header>
      <div className="split-info">
        <Card title="Submissions and URLs"><p>Your draft is sent to the configured screening API for analysis. Submitted addresses remain inactive. The application does not put raw drafts in browser storage, exported reports or application logs.</p></Card>
        <Card title="History and feedback"><p>Tab history is opt-in and disappears on reload. It retains type, risk band and time. The full Docker application can save derived metadata with separate consent and accepts one-time feedback with an assessment ID and selected reason.</p></Card>
        <Card title="What screening cannot tell you"><p>Rules mainly cover English phrases and can miss scams or flag legitimate requests. The service cannot verify a sender or destination. Risk bands are not fraud probabilities.</p></Card>
        <Card title="Hosting and operations"><p>The service processes network information for rate limits. The hosting provider may process request metadata separately. <a href={repository + '/blob/main/docs/SECURITY.md'}>Security documentation</a></p></Card>
      </div>
    </>
    default: return <Header title="Page not found">Open the <Link to="/scan">scanner</Link> or return <Link to="/">home</Link>.</Header>
  }
}
