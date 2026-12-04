# Deployment runbook

## Loopback and private deployment

Use one Linux host with Docker Compose. The default gateway binds only to `127.0.0.1`. Keep it loopback-bound. For an authorized private deployment, put a maintained TLS reverse proxy on the same host, restrict access with a private network or VPN and ingress authentication as appropriate, and direct authenticated traffic to the loopback gateway. Public deployment requires separate authorization.

| Variable | Default | Purpose |
|---|---|---|
| `WEB_PORT` | `8080` | Loopback gateway port |
| `CORS_ORIGINS` | empty | Explicit browser origins for cross-origin setups |
| `DETECTOR_SUBNET` | `10.231.196.0/28` | Isolated API network |
| `DETECTOR_DYNAMIC_RANGE` | `10.231.196.8/29` | API address pool inside the detector subnet |
| `DETECTOR_WEB_IP` | `10.231.196.2` | Static gateway address outside the dynamic range |
| `EDGE_SUBNET` | `10.231.196.16/28` | Web network with published loopback port |

If addresses overlap host routes or other Docker networks, choose disjoint ranges and keep the static web IP within the detector subnet and outside its dynamic range. Nginx replaces forwarding headers, and Uvicorn trusts only that static address. The default gateway sees the direct TCP peer. To preserve individual IPs behind TLS, terminate TLS on a network path with a stable, verified proxy peer, strip incoming forwarding headers at TLS ingress, and configure Nginx `set_real_ip_from` for that exact source and `real_ip_header X-Forwarded-For`. Confirm the source as seen inside the gateway. Never trust a published gateway, an unrestricted subnet, or forwarded headers alone. Apply per-client limiting at TLS ingress before traffic reaches any shared Docker NAT address. Until this is tested, the gateway may intentionally limit a shared peer.

Require HTTPS and redirect HTTP at the ingress. Use automated certificate renewal, modern TLS settings and a tested HSTS policy for the deployed hostname. Keep bodies, raw request paths and query strings out of ingress logs. Application CSP and cache controls are set behind the ingress. Preserve them through TLS termination.

## Release and rollback

1. Record the Git SHA and both image digests after CI passes and inspect base image security updates. Keep the previous image pair.
2. Run `docker compose config --quiet` and `docker compose up --build --wait`. Run `uv run --project backend --locked python scripts/smoke.py` against the default port. Confirm that the API remains unpublished and the gateway is loopback-only.
3. For private TLS ingress, verify the certificate, readiness response, offline analysis, feedback and identity boundaries from separate allowed clients. Test the deployment's resource and rate budgets under representative private traffic.
4. Follow status and latency by fixed route, together with Docker CPU, memory, restarts, health and gate rejections. Alert on sustained elevated 5xx/429 rates, failed readiness, resource saturation or certificate expiry. The API emits structured completed-request measurements. Nginx emits structured 4xx/5xx events. An empty upstream status means the gateway recorded no upstream response.
5. Roll back to the previous known-good image pair. Verify readiness and repeat the smoke check. The API has an eight-second shutdown deadline and Compose gives it 12 seconds. Restart clears feedback eligibility and counters. No data migration is required.

The API has 1 CPU and 192 MiB, and the gateway has 0.5 CPU and 96 MiB by default. Both services drop Linux capabilities, disallow privilege escalation and cap process counts. Compose uses the local log driver with 10 MB per file and three files per service. Limit any exported logs to a short operational window, such as seven days, and restrict access. Space-based rotation is local only.

Inspect gateway failure events with `docker compose logs --tail 30 web`. Use the readiness endpoint and fixed route and status fields when troubleshooting. Request-context Nginx error text can include user-controlled values and stays disabled. The local `scripts/check_gateway_logs.py` regression checks a gateway 413, upstream 422, and unmatched 404 for safe fields and absence of synthetic input markers.
