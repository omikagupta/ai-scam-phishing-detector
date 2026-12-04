# Signal Check

Signal Check helps people review unexpected messages and links. It returns a risk band and a list of specific warning signs. The web app sends submissions to its own API. The API processes URLs as strings and returns fixed explanations with no embedded submitted content.

![Desktop dashboard with a synthetic message assessment](docs/screenshots/assessment.png)

See the [mobile dark-mode screenshot](docs/screenshots/mobile.png) and [reproducible walkthrough](docs/DEMO.md).

## Quickstart

With Docker Compose v2 and a running Docker engine:

```sh
docker compose up --build --wait
curl --fail http://127.0.0.1:8080/health/ready
uv run --project backend --locked python scripts/smoke.py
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
  API --> Feedback[Expiring one-time feedback IDs]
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
| `POST /api/v1/feedback` | Accept consent and a fixed reason once per recent server-issued UUID |
| `GET /api/v1/model/info` | Report deployed method and limits |
| `GET /health/live` | Process liveness |
| `GET /health/ready` | Deployed analyzer readiness |
| `GET /openapi.json` | Machine-readable OpenAPI specification on the development API |

An assessment contains `analysis_id`, `classification`, `risk_band`, `risk_score` (currently null), `indicators` (code, explanation and integer rule weight), `model_version`, and `limitations`. Weight totals of zero, one to two, and three or more map to `low`, `review`, and `high`. The response header `X-Request-ID` supports diagnostics. Feedback returns 204 when accepted, 404 when the ID is unavailable, and 409 when it has already been consumed. Admission errors use 429/503 with `Retry-After` on the API.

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
npm run test:component
npm run build
npx playwright install chromium
npm run test:e2e
```

GitHub Actions runs these checks, including the automated accessibility scan, Compose startup and smoke tests, dependency audits, and Gitleaks scanning. Base images are pinned by digest and application dependencies are locked. [Local load measurements and conditions](docs/PERFORMANCE.md).

## Scope and limitations

The live analyzer uses deterministic rules. Positive and negative results can both be wrong. Low risk means few configured signals matched. Rules mainly cover English phrases and URL structure. URL reputation, redirections, attachments, sender authenticity, and actual page content are outside the assessment. Research covers chronological Spanish email and independent English email and SMS transfer. The external results show why the service keeps ML confidence disabled.

History is opt-in and held in the current tab. The API remembers up to 4,096 random assessment IDs for 15 minutes so people can send one feedback reason per assessment. Anonymous feedback remains separate from training.

- [Architecture and decision record](docs/ARCHITECTURE.md)
- [Training and evaluation](docs/ML_EVALUATION.md)
- [Security threat model](docs/SECURITY.md)
- [Deployment and rollback](docs/DEPLOYMENT.md)
- [Demo walkthrough](docs/DEMO.md)
- [Changelog](CHANGELOG.md)
- [Security reporting policy](SECURITY.md)
