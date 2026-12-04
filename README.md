# Signal Check

Signal Check helps people review unexpected messages and links. It returns a risk band and a list of specific warning signs. The web app sends submissions to its own API. The API processes URLs as strings and returns fixed explanations with no embedded submitted content.

## Quickstart

With Docker Compose v2 and a running Docker engine:

```sh
docker compose up --build --wait
curl --fail http://127.0.0.1:8080/health/ready
```

Open the dashboard at http://127.0.0.1:8080. Stop it with `docker compose down`.

For development, use Python 3.12, uv, and Node 24. In two terminals from the repository root:

```sh
cd backend
uv sync --locked --group ml
uv run --locked python -m uvicorn detector.api:app --no-access-log
```

```sh
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
```

Open http://127.0.0.1:5173. Vite proxies API requests to port 8000.

## Architecture

```mermaid
flowchart LR
  Browser[React dashboard] --> Proxy[Vite or Nginx]
  Proxy --> API[FastAPI v1]
  API --> Rules[Offline message and URL rules]
  API --> Logs[Request IDs, status, latency]
  Data[Licensed local CSV] --> Train[Offline grouped evaluation]
  Train --> Report[Aggregate evaluation and local research artifact]
```

## API

Set the base URL to `http://127.0.0.1:8000` for native development or `http://127.0.0.1:8080` for Compose.

```sh
curl --fail-with-body http://127.0.0.1:8000/api/v1/analyze/text \
  -H 'Content-Type: application/json' \
  -d '{"text":"Final warning: verify your account immediately."}'
curl --fail-with-body http://127.0.0.1:8000/api/v1/analyze/url \
  -H 'Content-Type: application/json' \
  -d '{"url":"http://support.example@billing.example:8080/"}'
```

| Route | Purpose |
|---|---|
| `POST /api/v1/analyze/text` | Analyze 1–8,000 characters of plain text |
| `POST /api/v1/analyze/url` | Analyze 1–2,048 characters of HTTP(S) URL or hostname |
| `POST /api/v1/feedback` | Accept an analysis UUID, a fixed reason and explicit consent |
| `GET /api/v1/model/info` | Report deployed method and limits |
| `GET /health/live` | Process liveness |
| `GET /health/ready` | Deployed analyzer readiness |
| `GET /openapi.json` | Machine-readable OpenAPI specification on the development API |

An assessment contains `analysis_id`, `classification`, `risk_band`, `risk_score` (currently null), `indicators` (code, explanation and integer rule weight), `model_version`, and `limitations`. Rule weight totals of zero, one to two, and three or more map to `low`, `review`, and `high`. The response header `X-Request-ID` supports diagnostics. Errors include a generic `detail` message and status 413, 415, 422, 429, 503 or 504 as appropriate.

## Verification

```sh
cd backend
uv sync --locked --group ml
uv run --locked ruff check
uv run --locked --group ml pytest -q
cd ../frontend
npm ci
npm run lint
npm run typecheck
npm run build
npx playwright install chromium
npm run test:e2e
```

GitHub Actions runs these checks, Docker Compose startup, dependency audits, and Gitleaks scanning. Docker images and Actions are version-tagged. Application dependencies are locked.

## Scope and limitations

The live analyzer uses deterministic rules. Positive and negative results can both be wrong. Low risk means few configured signals matched. Rules mainly cover English phrases and URL structure. URL reputation, redirections, attachments, sender authenticity, and actual page content are outside the assessment. The research benchmark covers anonymized Spanish email. Its results cannot establish performance on modern multilingual messages, SMS, or adversarial text.

History is opt-in and held in the current tab. Feedback accepts a fixed reason and consent. See the threat model for data handling and operational boundaries.

- [Architecture and decision record](docs/ARCHITECTURE.md)
- [Training and evaluation](docs/ML_EVALUATION.md)
- [Security threat model](docs/SECURITY.md)
- [Deployment and rollback](docs/DEPLOYMENT.md)
- [Demo walkthrough](docs/DEMO.md)
