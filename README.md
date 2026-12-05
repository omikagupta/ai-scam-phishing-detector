# Signal Check

Screen an unexpected message or URL for visible warning signs. Signal Check explains the patterns its rules matched and suggests a cautious next step. It treats submitted links as plain text and never visits them.

![Signal Check on desktop showing the matched time-pressure and credential-request patterns in a sample message](docs/screenshots/assessment.png)

[Mobile dark-mode screenshot](docs/screenshots/mobile.png) · [80-second demo](docs/DEMO.md) · [Research results](docs/ML_EVALUATION.md)

## Run locally

Install Docker with Compose v2, then run from the repository root:

```sh
docker compose up --build --wait
```

Open the [local dashboard](http://127.0.0.1:8080/) or check [readiness](http://127.0.0.1:8080/health/ready). Compose publishes the gateway on loopback and keeps the API on an internal network. Run `docker compose down` to stop both services. There is no public deployment. The [deployment runbook](docs/DEPLOYMENT.md) describes the checks required before private ingress.

The separate PostgreSQL overlay enables local accounts and opt-in metadata history. See the [Phase 5 setup and threat model](docs/PHASE_5.md).

For HTTPS, two API replicas, operational metrics and encrypted restore rehearsal, see the [Phase 6 private operations profile](docs/PHASE_6.md).

For native development, use Python 3.12, uv, and Node 24. Run these in separate terminals:

```sh
cd backend
uv sync --locked
uv run --locked python -m uvicorn detector.api:app --no-access-log
```

```sh
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
```

Open the [Vite development server](http://127.0.0.1:5173/). Vite proxies API calls to port 8000. Use the `ml` dependency group for offline research or the full Python test suite.

## Architecture

```mermaid
flowchart LR
  Browser[React dashboard] --> Gateway[Nginx or Vite proxy]
  Gateway --> API[FastAPI v1]
  Gateway --> Edge[Sanitized gateway failure events]
  API --> Rules[Offline message and URL rules]
  API --> Feedback[Expiring one-time feedback IDs]
  API --> Logs[Request IDs, route, status, latency]
  Input[Licensed research datasets] --> Train[Offline training and evaluation]
  Train --> Report[Aggregate metrics]
```

The browser sends text or a URL to the local service. The response contains the risk band, explanations, ruleset version, and limitations. Feedback sends a random assessment ID and a chosen reason with consent. Optional history keeps the input type and risk band in the current tab. The gateway reports failed requests with fixed route labels, status, duration, and upstream status. [Architecture and trade-offs](docs/ARCHITECTURE.md) · [Privacy and threat model](docs/SECURITY.md)

## API example

```sh
curl --fail-with-body http://127.0.0.1:8080/api/v1/analyze/text \
  -H 'Content-Type: application/json' \
  -d '{"text":"Final warning: verify your account immediately."}'
```

| Endpoint | Purpose |
|---|---|
| `POST /api/v1/analyze/text` | Screen a message of up to 8,000 characters |
| `POST /api/v1/analyze/url` | Screen an HTTP(S) address or hostname of up to 2,048 characters |
| `POST /api/v1/feedback` | Accept consent and one selected feedback reason per eligible assessment |
| `GET /api/v1/model/info` | List the current method and limitations |
| `GET /health/ready` | Check service readiness through the gateway |

The native API also provides `GET /openapi.json` and `GET /health/live`. Validation, rate limiting, and other failures use HTTP status codes. API responses include a generated `X-Request-ID` for troubleshooting.

## Testing evidence

The portfolio branch is checked by **42 pytest tests, 2 React component tests, and 4 Playwright flows**, including axe checks in light and dark mobile layouts. CI also builds both containers, checks their non-root users, runs gateway smoke and log-redaction regressions, audits locked dependencies, and scans the repository for secrets.

```sh
cd backend
uv sync --locked --group ml
uv run --locked ruff check
uv run --locked --group ml pytest -q
cd ../frontend
npm ci
npm run lint
npm run typecheck
npm run test:component
npm run build
npx playwright install chromium
npm run test:e2e
```

With Compose running, run from the repository root:

```sh
uv run --project backend --locked python scripts/smoke.py
uv run --project backend --locked python scripts/check_gateway_logs.py
```

[CI runs](https://github.com/omikagupta/ai-scam-phishing-detector/actions/workflows/ci.yml) · [Earlier local load test](docs/PERFORMANCE.md)

## Detection limits

The demo serves deterministic rules focused mainly on English phrases and visible URL structure. Even a low risk band leaves the sender, destination, and intent unverified. Attached files, redirects, page content, and reputation are outside the analyzer's scope.

The deployed **High** cutoff flagged zero of 390 positives in the Spanish held-out set. The offline text model performed much better on that Spanish split than on the independent English email, SMS spam, and synthetic Hindi evaluations. These results support keeping ML inference and confidence disabled. [Evaluation and corpus limitations](docs/ML_EVALUATION.md)

[Changelog](CHANGELOG.md) · [Security reporting policy](SECURITY.md)
