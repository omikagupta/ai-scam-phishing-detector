# Security threat model

| Threat | Current control | Residual risk |
|---|---|---|
| SSRF or tracking | The analyzer uses lexical parsing, IDNA and IP recognition. The API network is internal and the browser renders fixed descriptions as text. | The URL rules cannot verify redirects, page content, reputation or sender identity. |
| Script injection and unexpected redirects | The app validates response structure and response statuses. React escapes strings. The browser refuses API redirects. The gateway adds a restrictive CSP. | The frontend still trusts the configured origin's content and frontend artifacts. |
| Resource exhaustion | 64 KiB body cap, 16 concurrent API POST slots, bounded field lengths, four-second async deadline, reverse-proxy read and body limits, per-peer rate buckets, container quotas. | Async deadlines cannot preempt CPU work. Global distributed abuse still requires ingress capacity and limits. Docker NAT or an upstream proxy can aggregate clients. |
| Forwarded identity spoofing | Nginx overwrites the forwarding headers. Uvicorn trusts only the static Nginx IP on the internal network. The API has no published port. | Keep unrelated workloads off the internal network. A TLS proxy requires explicitly configured source trust to preserve individual client IPs. |
| Content leakage | Requests and errors log only allowlisted route labels, generated request IDs, latency and status. Nginx request/error logs are disabled. Browser history is opt-in and in memory. | Operators must keep access logs, URL/query capture and body capture disabled in extra ingress/APM layers. |
| Invalid feedback or poisoning | A server-issued UUID can be used once. At most 4,096 UUIDs and expiry/used flags are stored in memory for up to 15 minutes. Feedback exports fixed categories and aggregate counters solely for diagnostics. | A client can obtain more IDs by requesting analyses. Counters are anonymous. Restart and capacity eviction make old IDs unavailable. |
| Dependency supply chain | Frontend/Python lockfiles, pinned base image digests, dependency audits, secret scan and read-only non-root runtime root filesystems. | Pins need deliberate security updates. Application audits do not cover OS vulnerabilities or a compromised dependency maintainer. |
| Model supply chain | Production excludes research code and models. A separate CLI validates bounded, checksum-pinned research artifacts. | Record and independently verify provenance before accepting a digest. |

Input is held transiently for request processing and is excluded from persistent storage. The browser keeps drafts in memory. Local history stores derived result bands and modes, limited to 20 entries. Compose log rotation limits retained bytes per service. Set a time-based retention policy on exported logs and control access to the Docker host.

The gateway runs the pinned Nginx 1.30.8 binary with its own non-root configuration. This version includes the upstream resolver security fix. Treat distribution feeds and the Nginx vendor advisories as separate sources when reviewing future pins. [Nginx advisories](https://nginx.org/en/security_advisories.html)
