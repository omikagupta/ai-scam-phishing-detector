# Architecture and decision record

## ADR 001 — Keep analysis local to the API process

**Status** Accepted.

**Context** An anonymous portfolio MVP needs explainable analysis and minimal data retention. Real-time destination checks would introduce SSRF, tracking, and unpredictable resource use.

**Decision** Serve React behind the same origin as FastAPI. Use stateless offline analysis and a separate, offline ML evaluation command. Keep history as opt-in derived metadata in browser memory. Accept feedback as fixed categories and emit aggregate counters in structured logs.

**Consequences** There are no accounts, databases, or model-serving dependencies. API rate limits apply per process and directly observed peer. The Nginx gateway applies per-peer controls and the backend caps total work behind that gateway. Review aggregate throughput, upstream identity, and error rates before scaling horizontally. The offline rules do not verify the sender or destination.

## Request path

The UI posts JSON to fixed routes. Middleware admits limited work, bounds body size and time, and emits status and duration with a generated request ID. Pydantic enforces the schema. Rules emit stable indicator codes and fixed descriptions. React renders those descriptions and provides verification advice. Health endpoints separately identify process and analyzer readiness.
