# Changelog

## Unreleased

- Restore keyboard focus to the history row after cancellation and to the history heading after a successful deletion.
- Refresh setup instructions and add portfolio evidence, interview notes and a local-only release checklist.

- Refined the screening workflow with keyboard navigation, per-mode drafts, clear-draft controls, categorized findings, and separate interpretation and follow-up guidance.
- Added failure-only Nginx diagnostics with fixed route labels and a Compose regression that checks for raw input leakage.
- Updated the demo, refreshed screenshots from the running app, and added dark-mode mobile accessibility and focus coverage.

## 0.2.0

- Added a 15-minute, capacity-limited registry for one-time anonymous feedback and a separate aggregate feedback log event.
- Hardened JSON validation, timeouts, admission limits, URL parsing, error sanitization and proxy identity handling.
- Added runtime response validation, expired-feedback handling, stale-result clearing and accessible input descriptions.
- Added regression, component, automated accessibility, Compose smoke and controlled load checks.
- Separated deployed rule cutoffs from tuned baselines and added independent English email and SMS research comparisons.
- Pinned image digests and added Compose filesystem, process, memory, CPU and log limits.
- Updated the gateway to Nginx 1.30.8, which includes the upstream resolver security fix, while keeping the process non-root.

## 0.1.0

- Introduced the local rules-based message and URL dashboard and FastAPI v1 API.
- Added offline text-classifier development, locked dependencies and Compose deployment.
