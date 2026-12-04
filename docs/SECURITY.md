# Security threat model

| Threat | Control | Residual risk |
|---|---|---|
| SSRF and tracking | URL parsing, IDNA and IP recognition are lexical only. Compose isolates the API on an internal network. | Future URL reputation or fetching would require a separate reviewed design. |
| Script injection | React renders text, the API returns fixed descriptions, and the gateway provides a restrictive CSP. | Direct Vite development uses hot reload and is for localhost. |
| Resource exhaustion | 64 KiB body cap, 8,000 message and 2,048 URL character caps, fixed bounded regexes, 16 API POST slots, four-second asynchronous deadline, and gateway limits. | Async deadlines do not preempt CPU work. Edge limits and host resource monitoring are required for public exposure. |
| Rate limit bypass | The gateway limits direct peers. Uvicorn ignores forwarded headers and the API uses the socket peer. | Behind a shared proxy the limits are shared. Rotate or tune the architecture only after defining trusted client identity. |
| Log injection and privacy | Access logging disabled, generated request IDs, fixed outcome fields, JSON logs, and generic validation errors. | Operators must disable body capture and query logging in any additional proxies or monitoring services. |
| Model supply chain | Production has no artifact loader. Research loading accepts bounded, checksum-verified structured data. | A checksum verifies expected bytes. Obtain it through an independently trusted source. |
| Feedback poisoning | Anonymous feedback is rate-limited, restricted to three categories, and gated by consent. Analysis IDs are validated but are not linked to stored requests. | Counters can be biased by anonymous traffic. They are diagnostic and never become training labels. |

Submissions travel to the configured API for processing and are held in memory for the request. The browser keeps the current draft and result until the tab closes or reloads. Opt-in history stores up to 20 result bands and modes in memory, and can be deleted. Server logs include request ID, route, status and elapsed time. Feedback logs contain category and running count. Choose operational retention and rotate logs before deployment.

Do not paste passwords, one-time codes, or personal details. Verify unexpected requests with an independently known contact channel. Low risk cannot guarantee safety.
