# Architecture and decisions

## ADR 001 — Keep analysis inside the API process

The gateway serves React and proxies fixed API paths. FastAPI performs offline lexical analysis and returns fixed explanatory indicators. No lookup, link navigation, credentials, accounts, model serving, or database is required. Browser history holds only derived metadata and is opt-in. Anonymous feedback uses temporary IDs and aggregate counts.

## ADR 002 — Trust a single gateway address

The public-facing connection ends at the gateway. The isolated app network gives that gateway a stable address. It overwrites incoming forwarding headers and the API accepts forwarded identity only from the configured gateway address. This separates per-client counters behind Nginx without trusting headers at a raw backend connection. External ingress needs its own explicit peer trust and limits.

## ADR 003 — One API worker and bounded ephemeral feedback

A single worker owns the admission and rate state plus a fixed-capacity expiring analysis ID registry. Register and consume operations have no asynchronous gaps. Duplicate submissions return a conflict, while unknown, expired or evicted IDs use the same unavailable response. The worker buffers bounded JSON before replaying it over ASGI, and finishes route handling before sending the small response. These choices make timeout and privacy behavior testable. Scaling to multiple workers or replicas requires shared limiter and one-time ID state, or a deliberate replacement design.

## ADR 004 — Keep model evaluation separate from inference

Fit research models on a chronological corpus, fix costs and decision thresholds on validation, and apply them unchanged to external corpora. Export only aggregate diagnostics and local, checksum-verified model parameters. The research deployment decision is separate from the live rule engine.

## ADR 005 — Observe gateway failures without raw request logs

The API cannot observe failures Nginx generates before proxying. The gateway emits a separate event on 4xx and 5xx responses with fixed route labels, status, upstream status and request duration. This supports distinguishing edge rejections from application responses while excluding raw request data and network identities. Keep request-context Nginx errors suppressed and use container health and the versioned smoke test for deeper diagnostics.
