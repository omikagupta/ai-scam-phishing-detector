# Deployment

Run the two images on one small Linux host with Docker Compose and an existing HTTPS reverse proxy. Publish only the TLS ingress. Keep the Compose web port loopback-bound and the API private. Maintain certificate renewal, patch the host and base images, and verify that the ingress never captures bodies. Reserve public rollout for a separately authorized operation.

| Variable | Default | Meaning |
|---|---|---|
| `WEB_PORT` | `8080` | Loopback host port for the web gateway |
| `CORS_ORIGINS` | empty | Comma-separated explicit origins for cross-origin development or equivalent deployments |

Run `docker compose config --quiet`, `docker compose up --build --wait`, and check `/health/ready` through both localhost and TLS ingress. Smoke-test both analyzer modes with reserved examples. In production, aggregate the API JSON lines by route and status and calculate p50/p95 latency and 5xx/429 rates. Set short retention and avoid request-body or URL dimensions. The backend logs per-request latency and supports graceful shutdown. The Nginx gateway adds CSP, nosniff, and referrer policy. Configure HSTS at the HTTPS ingress once its TLS policy is verified.

Record the Git SHA and deployed image digests. Retain the previous known-good image pair. To roll back, redeploy that pair, wait for readiness, and repeat both smoke checks. No storage migration is needed.

At the default backend limit, the gateway shares one 30-per-minute backend budget. This suits a low-traffic demonstration. Validate expected load and upstream peer semantics before advertising public availability.
