# Signal Check

[Open the live Signal Check portfolio preview](https://ai-scam-phishing-detector-lyart.vercel.app/)

The preview offers anonymous message and URL screening. Accounts and ML inference are disabled. Formal firewall acceptance is pending.

Signal Check helps people inspect an unexpected message or URL before responding. It identifies visible warning signs such as time pressure, credential requests and misleading URL structure. Each assessment explains the matched signals and offers a practical next step. Submitted links stay inert and are never fetched. A low-risk result leaves the sender and destination unverified.

![Signal Check product website on desktop](docs/images/website-home.png)

[Mobile threat library](docs/images/website-threats-mobile.png) · [80-second walkthrough](docs/DEMO.md) · [Portfolio and interview notes](docs/PORTFOLIO.md)

## Website routes

- `/` introduces the screening workflow. `/scan` runs the scanner and exports derived assessment summaries.
- `/threats` filters synthetic examples and opens them in the scanner. `/safety` links to official reporting resources.
- `/history` keeps up to 20 opt-in assessment records in memory for the current tab.
- `/how-it-works`, `/about` and `/privacy` document the pipeline, on-demand readiness check and data boundaries.

The private account panel is on `/scan` in the full application. The Vercel anonymous profile continues to use `VITE_SIGNAL_API_ORIGIN` and hides accounts and feedback. The frontend route rewrites apply only to product pages. The API routing and firewall configuration are unchanged. See the [Vercel runbook](docs/VERCEL_DEMO.md) and [Render profile](docs/RENDER_DEMO.md). No live settings were changed.

## What it does

- Screens messages and HTTP(S) addresses with deterministic rules. Returns a risk band, explanations, a ruleset version and limitations. Confidence scores are disabled.
- Supports anonymous use and optional accounts. Saving is opt-in for each assessment and retains only metadata. Users can filter and delete history or delete their account.
- Accepts consented feedback with a short-lived, one-use assessment ID and a predefined reason. Feedback excludes submitted content and stays out of training data.

## Run locally

Install Docker and Compose v2. From the repository root, start anonymous screening:

```sh
docker compose up --build --wait
```

Open the [dashboard](http://127.0.0.1:8080/) or [readiness endpoint](http://127.0.0.1:8080/health/ready). The gateway binds to loopback. Stop the stack with `docker compose down`.

To try accounts and saved history, stop the anonymous stack first. With Python 3.12 available, generate the local database secret once and start the accounts overlay:

```sh
python -c "from pathlib import Path; import secrets; p=Path('data/db-password'); p.parent.mkdir(exist_ok=True); p.open('x').write(secrets.token_hex(32))"
docker compose -f compose.yaml -f compose.accounts.yaml up --build --wait
```

Reuse the existing password file on subsequent starts. Use the same overlay flags with `down` to stop it. The ignored `data/` directory holds local secrets. [Account setup and threat model](docs/PHASE_5.md) · [Native development and deployment](docs/DEPLOYMENT.md)

Try the API with a synthetic message:

```sh
curl --fail-with-body http://127.0.0.1:8080/api/v1/analyze/text \
  -H 'Content-Type: application/json' \
  -d '{"text":"Final warning: verify your account immediately and send your code."}'
```

## How it works

```mermaid
flowchart LR
  Browser[React and Vite UI] --> Gateway[Nginx gateway]
  Gateway --> API[FastAPI v1]
  API --> Rules[Message rules and lexical URL parsing]
  API --> Feedback[Expiring feedback registry]
  API --> DB[(Optional PostgreSQL)]
  API --> Ledger[(Private deletion ledger and witness)]
  DB --> Backup[Encrypted backup and isolated restore]
  Ledger --> Backup
  Data[Licensed research corpora] --> Research[Offline scikit-learn evaluation]
  Research --> Metrics[Aggregate reports]
```

The runtime uses React, Vite, Python, FastAPI, PostgreSQL, Nginx and Docker Compose. Text matching and lexical URL parsing map visible features to transparent rules; they do not inspect destinations, redirects, attachments or reputation. The research pipeline uses scikit-learn and stays outside the serving path.

Accounts use salted scrypt password hashes and opaque server-side sessions with Secure, HttpOnly, SameSite=Strict cookies. Mutations enforce exact-origin and CSRF checks. Parameterized, owner-scoped queries isolate history. The database stays on an unpublished network, and the private profile separates migration and runtime roles. Raw submissions, credentials and session tokens stay out of application logs. Private recovery uses encrypted archives, an independent deletion ledger and witness, and externally verified recovery authorization. [Architecture](docs/ARCHITECTURE.md) · [Security](docs/SECURITY.md) · [Disaster recovery](docs/PHASE_7.md)

## Detection research

The deployed High band flagged **0 of 390** positive Spanish emails in the documented holdout. A validation-selected rules threshold of zero flagged every example, exposing the false-positive cost of widening that cutoff without representative evidence. In offline research, a character SVM reached 0.990 average precision on Spanish email and 0.286 on original English email. These are research results, and they do not establish production performance. Real multilingual coverage and calibration remain unvalidated, so ML inference and confidence remain disabled. [Evaluation, data provenance and reproduction](docs/ML_EVALUATION.md)

## Verification and deployment

[Production release audit and scope decisions](docs/RELEASE_AUDIT.md)

The existing Vercel endpoints respond over HTTPS. Anonymous release approval remains pending the [operator acceptance checks](docs/VERCEL_DEMO.md#operator-acceptance-and-evidence).

The verified integrated baseline passed **68 backend tests**, three React component tests, four Playwright flows, mobile account and accessibility checks, dependency audits, secret scanning and the private Compose recovery drill. Phase 11 adds a focused history-deletion keyboard regression. [Integrated CI](https://github.com/omikagupta/ai-scam-phishing-detector/actions/workflows/ci.yml) · [Controlled local measurements](docs/PERFORMANCE.md)

```sh
uv run --project backend --locked ruff check backend ops
uv run --project backend --locked --group ml --group ops python -m pytest -q backend/tests
cd frontend
npm ci
npm run lint
npm run typecheck
npm run test:component
npm run build
npx playwright install chromium
npm run test:e2e
```

**Locally validated. Private and public deployment remain NO-GO.** The target must demonstrate trusted ingress, independent erasure recovery, scheduled off-host backups, delivered alerts and representative load. No qualifying free complete deployment has been verified. [Release preparation](docs/RELEASE_PREPARATION.md) · [Production acceptance](docs/PRODUCTION_ARCHITECTURE.md)

[Changelog](CHANGELOG.md) · [Security reporting](SECURITY.md)
