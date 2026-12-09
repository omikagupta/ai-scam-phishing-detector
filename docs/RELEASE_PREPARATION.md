# Release preparation

Proposed tag **`v0.3.0-local-demo`**. The name follows the existing local-demo tag convention and advances beyond the changelog’s 0.2.0 entry. It denotes a locally validated portfolio milestone. No tag or release has been published.

## Proposed release notes

- Explainable rules-based message and offline URL screening with an accessible desktop and mobile workflow.
- Optional accounts, secure sessions, consented metadata history, filters and account erasure.
- Action-first assessment guidance and keyboard focus restoration after cancelling or confirming a history deletion.
- Private Compose rehearsal with separate database roles, encrypted backups and deletion-preserving isolated recovery.
- Reproducible offline ML research with documented transfer failures. Serving and confidence stay disabled.

## Release checklist

1. Verify the review head and successful required CI, including the PostgreSQL browser lifecycle and private recovery rehearsal.
2. Reproduce anonymous and account-enabled setup using the [README](../README.md). Use synthetic inputs for any screenshots or walkthrough.
3. Review repository diffs and exclude local secrets, raw corpora and generated development/test outputs. Keep pinned inputs, lock files, aggregate evaluation evidence and reviewed screenshots.
4. If a release is later authorized, tag the verified integrated commit after review. Describe the evidence as local or CI evidence and retain the deployment NO-GO decisions.

## Deployment remains blocked

No zero-cost option has been verified for the full account-enabled topology. Private staging needs an authorized host and trusted VPN ingress, independently qualified ledger and witness storage, a separate signed recovery authorization process, encrypted off-host archives and an external alert recipient. Target drills must prove rollback fencing, deletion preservation under host loss and actual recovery timing. Public release additionally needs the intended edge and representative load checks, plus explicit publication authorization. [Staging instructions](STAGING.md) · [Production gates](PRODUCTION_ARCHITECTURE.md)
