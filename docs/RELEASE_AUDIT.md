# Production release audit

Baseline: `5b71adf0b645dafd3e74679baf0595787fc41c23` on main. [Baseline CI](https://github.com/omikagupta/ai-scam-phishing-detector/actions/runs/48385211574)

## Prioritized findings

| Severity | Evidence | Resolution or release gate |
| --- | --- | --- |
| P1 | The Vercel entry point checks an environment assertion and parses a single platform IP. It cannot establish that the shared WAF rule actually covers the target and all its aliases. | Keep public launch gated on operator evidence and controlled target acceptance. |
| P1 | The private restore tool compares the freeze receipt to authenticated ledger and witness state. Independent authorization requires the incident register described in Phase 7. The real storage topology and authorization process still lack target evidence. | Keep private staging and public accounts gated. |
| P2 | The merged Vercel frontend supplied route rewrites without the document security headers used by the Nginx profile. Hosted screening responses had no explicit cache prohibition in the Vercel entry point. | Add document CSP, anti-framing, no-referrer and nosniff policies. Mark hosted API responses no-store and test the response headers. |
| P2 | The offline research fails the existing English transfer, Spanish selective recall and calibration gates. The deployed High cutoff misses the documented Spanish positives. | Keep inference disabled. Improve coverage only against independent evidence. |
| P3 | Docker and Vercel require different entry points and ingress operating procedures. | Document the release order and ownership in the existing runbook. |

No P0 was identified in the reviewed code and existing evidence. This audit does not certify an independently operated target.

## Architecture decision

Use the existing Vercel Hobby frontend plus FastAPI function for the anonymous candidate. Browser requests go directly to the API with exact-origin CORS and omit credentials. The backend needs a verified project-wide Hobby WAF limit. Render Free remains a candidate only after trusted ingress attribution is established. Cloudflare Pages can serve the UI, while Workers would need a Python packaging and shared admission port. The current browser-only option would need a second engine implementation and parity testing across Unicode, IDNA and lexical parsing. Preserve the existing Python engine. Keep PostgreSQL and recovery in the private Docker profile, and keep research offline.

[Vercel Hobby](https://vercel.com/docs/plans/hobby) · [Render Free](https://render.com/docs/free) · [Workers limits](https://developers.cloudflare.com/workers/platform/limits/) · [Python Workers packages](https://developers.cloudflare.com/workers/languages/python/packages/)

## Security and research evidence

- `accounts.py` checks exact Origin and session-bound CSRF on authenticated writes. History SQL binds the authenticated owner and uses parameters. `001_accounts.sql` cascades account deletion to sessions and history. Password verification uses bounded scrypt and the browser receives a Secure, HttpOnly, SameSite=Strict cookie.
- `protection.py` bounds body size, request time, peer budgets and concurrent work. Nginx allows only its configured trust path to the private API. Vercel registers neither account routes nor internal metrics in the anonymous profile. URL rules parse submitted strings without a network client. The React UI renders input-derived text as text. Request diagnostics use fixed labels.
- The PostgreSQL migration and runtime roles are separate in the private profile. The encrypted restore path fences connections, clears sessions and reconciles deletion records. The incident register and durable stores require independent target qualification.
- The Spanish character-SVM research reported 0.990 average precision, 0.792 effective recall and 0.115 calibration error. English email average precision was 0.286. The serving High cutoff flagged 0 of 390 Spanish positives. Existing Hindi evidence includes synthetic data and positive-only smishing reports. Neither can establish representative Hindi precision. See the split, leakage and provenance controls in [ML evaluation](ML_EVALUATION.md) and [release gates](ML_V2_PROTOCOL.md).

[OWASP CSRF guidance](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html) · [OWASP SSRF guidance](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html)

## Release decisions

### Anonymous target observations

Read-only HTTPS checks returned 200 for the existing frontend's `/scan` and the API's `/health/ready`. The served JavaScript bundle contains the API hostname that PR #15 permits in CSP. The readiness response reported `rules-2` with `Cache-Control: no-store`. The observed frontend response lacked a CSP header. These observations do not identify the deployment commit or verify that the WAF rule, quota, logging and client attribution are correct. See the [operator acceptance and evidence checklist](VERCEL_DEMO.md#operator-acceptance-and-evidence).

| Scope | Decision and remaining evidence |
| --- | --- |
| Local portfolio | GO based on application, browser and Compose CI evidence. |
| Public anonymous | NO-GO pending authorized target access, live WAF and attribution evidence, deployed headers, availability and confirmed Hobby billing settings. |
| Private account-enabled staging | NO-GO pending independent storage, current recovery authorization, delivered alerts and measured recovery drills. |
| Full public account-enabled production | NO-GO pending private gates, public ingress and representative load evidence. |
| Production ML inference | NO-GO pending independent representative evaluation and explicit scope approval. |

The selected hosting candidate targets ₹0/month with Hobby quotas. The audit incurred ₹0 in new infrastructure cost. Actual provider settings, quota exhaustion and availability were not verified. Follow the [Vercel deployment and rollback runbook](VERCEL_DEMO.md) and [production acceptance gates](PRODUCTION_ARCHITECTURE.md).
