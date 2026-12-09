# Signal Check product refinement

The baseline was inspected in Chromium against the local React, gateway, FastAPI and PostgreSQL stack. The desktop landing gave the headline more room than the primary workflow, the account entry was below the workspace, and assessment guidance followed the full indicator list. On mobile, opening an empty saved history led to a count without an explanation. The baseline account flow registered a synthetic account, signed in, opened saved history and deleted the account. Existing fixtures and new regressions also exercise degraded states without using real submissions.

| Flow | Before | After |
| --- | --- | --- |
| Desktop landing and screening | [Screenshot](images/product-before-desktop.png) | [Screenshot](images/product-after-desktop.png) |
| Desktop assessment | [Screenshot](images/product-before-result.png) | [Screenshot](images/product-after-result.png) |
| Mobile saved history | [Screenshot](images/product-before-mobile.png) | [Screenshot](images/product-after-mobile.png) |

## What changed

1. Put screening closer to the top with a compact introduction, shorter text field and quieter assessment empty state. Added a direct account link while preserving lazy session initialization.
2. Put the recommended action immediately after the verdict. Keep the matched indicators and ruleset explanation available below. Low-risk results explicitly say that they cannot establish safety.
3. Require confirmation for single-record deletion, clarify that bulk deletion ignores filters, and make the empty history state actionable through the existing filters. Clear pending save consent after an authorization failure. An expired session falls back to anonymous screening without resending account consent on retry. Cancel superseded history reads.
4. Keep uploads, URLs and credentials out of screenshot evidence. The assessment screenshots use the existing synthetic message and the mobile images show empty history only.

## Detection and deployment

No rule or threshold changed. The existing evaluation recorded zero High-band detections among 390 positive Spanish emails. A validation threshold of zero flagged every example, illustrating the false-positive cost of a blanket reduction. The SMS proxy and synthetic Hindi results do not establish production phishing coverage. The interface now surfaces the mainly English coverage, possible misses and the fact that legitimate messages can also match. [Existing evaluation](ML_EVALUATION.md)

ML inference remains disabled, submitted links stay offline, and consented account storage and recovery are unchanged. Deployment is still blocked pending verified target ingress, operational alerts, independent deletion recovery, off-host backups and production load evidence. [Production acceptance](PRODUCTION_ARCHITECTURE.md)
