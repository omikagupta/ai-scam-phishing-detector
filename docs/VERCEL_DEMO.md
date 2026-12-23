# Vercel Hobby screening profile

This profile serves anonymous screening only. The existing Docker entry point still provides local accounts, history, feedback and private recovery. The Vercel entry point omits account routes, feedback, schema and internal metrics. Feedback depends on single-process state in Docker. URL analysis remains lexical and ML inference remains disabled.

The browser sends credential-free HTTPS requests directly to the API. This avoids passing client attribution through a frontend rewrite. Vercel documents the platform-provided `X-Vercel-Forwarded-For` header; the function requires exactly one valid IP and ignores other forwarding headers. CORS allows the exact frontend origin. CORS does not protect the API against direct HTTP clients, so the backend project must enforce its own WAF rate limit.

## Settings

| Project | Setting | Value |
| --- | --- | --- |
| Existing frontend | Root Directory / Framework Preset | `frontend` / Vite |
| Existing frontend | Install / Build / Output | `npm ci` / `npm run build` / `dist` |
| Existing frontend | Production variable | `VITE_SIGNAL_API_ORIGIN=https://<verified-backend-production-alias>.vercel.app` without trailing slash. Copy the actual backend alias from Vercel. |
| `signal-check-api` | Root Directory / Framework Preset | `backend` / FastAPI |
| `signal-check-api` | Entrypoint / runtime | Auto-detect `main.py` / Python 3.12 from `pyproject.toml`. Leave install, build and output overrides unset. |
| `signal-check-api` | Production variable | `CORS_ORIGINS=https://ai-scam-phishing-detector-lyart.vercel.app` |
| `signal-check-api` | Production variable | `SIGNAL_VERCEL_WAF_READY=1`, only after the WAF rule is published. Leave unset on unverified deployment environments. |
| `signal-check-api` | System environment | Enable automatic system variables so Vercel supplies `VERCEL=1`. Do not set it manually. |

Do not configure database credentials or add an API rewrite. Keep both projects on Hobby for personal/noncommercial use. Verify that the WAF pricing screen and workspace require no paid activation or overages before publishing the rule. Vercel documents a single Hobby rate-limit rule per project and 1 million included allowed requests. Hobby usage exhaustion can pause service. The function preserves the app's 64 KiB cap inside Vercel's documented 4.5 MB ingress cap. [Hobby](https://vercel.com/docs/plans/hobby) · [Rate limit pricing](https://vercel.com/docs/vercel-firewall/vercel-waf/rate-limiting) · [Function limits](https://vercel.com/docs/functions/limitations)

## Configure and verify the edge

The frontend document CSP allows API connections to `https://signal-check-api.vercel.app`. Verify this is the actual approved backend alias before building. If the authorized alias differs, update the exact CSP origin and the frontend build variable together. Verify document headers on the home page and a directly opened product route. Check `Cache-Control: no-store` on an analysis response.

1. In **signal-check-api → Firewall → Configure → Custom Rules**, create one rule matching **all requests** so preflights, alternate deployment aliases and direct API access cannot route around the policy. Use the **Rate Limit** action, **IP** as the counting key, **Fixed Window**, **60 seconds**, **30 allowed requests**, and **429** when exceeded. Publish the rule and confirm which deployment environments it protects. This is the shared admission control across function instances. The Python limit is a per-instance backstop, and the environment variable is an operator assertion, not a WAF probe.
2. With authorized hosting access, verify the rule in the intended environment and authorization scope before setting the readiness variable. On the first controlled rollout use synthetic input. Verify a valid HTTPS certificate, both screening modes, an allowed CORS preflight, rejection of an unrelated preflight, absence of credentials and 404 for accounts, feedback, schema and metrics.
3. On the approved target, verify a single client cannot change its observed quota by sending forwarding headers, that a second network retains its own quota, and that calls via the backend alias and available alternate deployment aliases remain subject to the same project policy. Confirm the 429 appears in the Firewall event view even when invocations are served by different instances. Check raw drafts and headers are not retained in application or enabled provider request logs. If any binding, billing, identity or shared-limit check fails, leave the readiness variable unset or remove it and redeploy.
4. Set the frontend build variable and redeploy only after backend verification. Check desktop and mobile using the actual configured frontend URL. No application-level rewrite or third-party proxy sits in front of the backend. [Request headers](https://vercel.com/docs/headers/request-headers) · [FastAPI preset](https://vercel.com/docs/frameworks/backend/fastapi)

## Rollback

If the firewall or attribution acceptance fails, remove the readiness assertion and redeploy the backend to fail closed. Restore the last approved frontend and backend deployments as a compatible pair only after checking the active WAF rule and exact CSP origin. Record both deployment IDs and rerun readiness and screening with synthetic input before reopening traffic.

## Operator acceptance and evidence

1. Obtain PR approval and merge authorization. In Vercel, verify the frontend production alias `ai-scam-phishing-detector-lyart.vercel.app` and backend alias `signal-check-api.vercel.app`. Record the deployment IDs and source commit for both. Check Hobby plan, free WAF allowance and absence of billable add-ons in the workspace. Keep the hosted profile free of database credentials.
2. Verify the project-wide WAF rule and environment settings above. During an authorized test window, confirm one client's quota spans the production alias and any other public alias that serves the function, that a second network has a separate budget, and that the firewall event identifies the expected client. Record redacted event IDs and status codes. Application-local 429 responses alone do not demonstrate edge enforcement.
3. Run the checks below against the approved deployment. Record timestamp, status and selected headers. The scanner document should return 200 with CSP allowing the exact API origin, `nosniff` and `no-referrer`. Readiness should return 200 and `no-store`. Both scans should return 200 with the exact allowed CORS origin, no credential allowance, `no-store` and a null risk score. A preflight from an unrelated origin should fail without an allow-origin header. Verify that public account routes, feedback, schema and internal metrics return 404.
4. Repeat text and URL screening in a desktop and mobile browser. Use a unique synthetic marker and confirm it is absent from enabled provider and application logs. Save redacted evidence for these checks and the quota policy. Publish only after every gate passes.

```sh
site=https://ai-scam-phishing-detector-lyart.vercel.app
api=https://signal-check-api.vercel.app
curl -fsS -D - -o /dev/null "$site/scan"
curl -fsS -i "$api/health/ready"
curl -fsS -i -X OPTIONS "$api/api/v1/analyze/text" -H "Origin: $site" \
  -H 'Access-Control-Request-Method: POST' -H 'Access-Control-Request-Headers: content-type'
curl -sS -i -X OPTIONS "$api/api/v1/analyze/text" -H 'Origin: https://other.example' \
  -H 'Access-Control-Request-Method: POST' -H 'Access-Control-Request-Headers: content-type'
curl -fsS -i "$api/api/v1/analyze/text" -H "Origin: $site" \
  -H 'Content-Type: application/json' --data '{"text":"Synthetic demo: verify your account immediately."}'
curl -fsS -i "$api/api/v1/analyze/url" -H "Origin: $site" \
  -H 'Content-Type: application/json' --data '{"url":"https://example.test/"}'
```
