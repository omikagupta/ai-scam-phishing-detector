# Render Free anonymous demo

The complete account-enabled Docker stack remains separate. This image serves React and the gateway from one origin, binds FastAPI to loopback, and explicitly omits account routes and database access. The gateway allows only the screening, feedback and model-info API routes. Browser tab history remains opt-in and in memory. The production rules and offline URL analysis are unchanged. ML inference stays disabled.

[Render documents a single forwarded HTTP port](https://render.com/docs/web-services) and [describes proxying client addresses](https://render.com/articles/how-render-handles-ddos-attacks). Its [proxy walkthrough](https://render.com/articles/how-to-proxy-analytics-through-your-own-domain) treats illustrative private ranges as unverified and asks operators to confirm actual peers and forwarding behavior. This repo has no authoritative service-specific ingress CIDRs or verified hop chain. Render's outbound ranges and generic private ranges are unsuitable as inputs. A public Render URL is **NO-GO** until those facts are established.

## Local reproduction

```sh
docker build -f ops/render/Dockerfile -t signal-render-demo .
docker run -d --rm --name signal-render-demo \
  -e SIGNAL_TRUSTED_PROXY_CIDRS=127.0.0.2/32 signal-render-demo
docker exec -i signal-render-demo python - < ops/render/check.py
docker stop signal-render-demo
```

The fixture supplies a simulated trusted socket peer and trailing proxy hop. Spoofed prefixes do not change the effective client's budget. The fixture also checks that an untrusted socket, missing attribution, and account paths cannot use the API. The fixture CIDR is for local testing only.

## Operator acceptance

1. Obtain Render confirmation of the immediate ingress peers and every trailing forwarding hop for the service, and verify that Render always appends the genuine client address before those trusted hops even when callers supply forwarding headers. Confirm that no other tenant or route can originate traffic from a trusted peer. Document IPv4/IPv6 behavior, duplicate and malformed headers, alternate entry routes and how ranges change. Keep the deployment blocked if Render cannot substantiate these properties.
2. Once an authorized, isolated host-validation method is available, use the repository root, Dockerfile `ops/render/Dockerfile`, one Free web service, port `10000`, and health path `/health/ready`. Disable automatic deploys. Set `SIGNAL_TRUSTED_PROXY_CIDRS` to only the verified peer and hop CIDRs, comma separated. Keep database credentials and storage out of this service. There is no bundled default trust. The gateway rejects direct screening requests from untrusted socket peers and requests that resolve only to trusted infrastructure.
3. Confirm a normal HTTPS chain and that HTTP redirects to HTTPS. From two authorized independent networks, verify that changes to caller-supplied forwarded values never create fresh quota for one client and that the second client retains its own quota. Confirm that provider alternate paths cannot bypass the gateway or reach port 8000. Verify that account routes, internal metrics and API schema remain inaccessible.
4. After idle sleep, verify recovery through the original page and a deliberate user retry. Check desktop/mobile, keyboard and same-origin requests. Use synthetic input and confirm access/error logs do not contain request content. Verify no paid option or overage mechanism is enabled. Render Free has idle spin-down and shared monthly quotas. [Free limits](https://render.com/docs/free)

The local fixture does not establish real Render ingress behavior. Do not expose an account-enabled profile or publish a demo URL without the relevant approval and accepted evidence.
