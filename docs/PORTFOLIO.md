# Signal Check portfolio notes

Signal Check is a React and FastAPI cybersecurity application that explains rule-based warning signs in suspicious messages and URLs. It supports anonymous screening and optional PostgreSQL accounts with consented metadata history. URL analysis stays offline, and ML is a separate research pipeline.

## Resume bullets

- Built a React and FastAPI screening application with explainable risk bands for messages and URLs, lexical URL analysis without destination requests, and consented feedback using single-use assessment IDs.
- Implemented PostgreSQL accounts with scrypt, secure server-side sessions, CSRF-protected writes, owner-scoped history, and cascading account erasure.
- Designed encrypted PostgreSQL recovery with an authenticated deletion ledger, separate witness and isolated reconciliation; verified replica sessions, erasure and database interruption in Compose.
- Built reproducible scikit-learn transfer evaluations and release gates; measured research average precision of 0.990 on Spanish email versus 0.286 on original English email and kept ML serving disabled.

## 60-second interview explanation

I built Signal Check to help people decide what to verify before responding to a suspicious message or link. The React interface sends plain text to FastAPI, which applies deterministic rules and explains the signals it finds. It never visits the URL. Anonymous screening works without an account, and signed-in users can save only derived metadata for a specific assessment. The hardest backend problem was making deletion survive recovery. The private profile records erasures in an authenticated ledger before acknowledging them, and the restore process reconciles them before a recovered database can be reviewed. I also evaluated lightweight ML models. Strong results on one Spanish email corpus did not transfer to independent English email, so ML stays offline. CI covers browser accessibility, account flows and recovery. Cloud deployment still requires target-host evidence.

## Interview questions

| Question | Answer |
| --- | --- |
| 1. Why parse URLs locally? | Lexical analysis can explain visible structure without contacting an untrusted destination or exposing a user’s interest to it. It cannot assess page content or reputation. |
| 2. What does a risk band mean? | It describes matched rule patterns at a fixed cutoff. It is neither a probability nor a verification of safety. |
| 3. How do sessions work across replicas? | The browser holds an opaque cookie token, and PostgreSQL stores its digest and expiration. Either API replica can validate the same session. |
| 4. How are account writes protected? | The service checks the exact configured origin and a session-bound CSRF token, and authenticates via a host-only cookie. |
| 5. How does history avoid IDOR? | History queries and mutations bind each record to the authenticated owner, and SQL parameters keep IDs and filters separate from query structure. |
| 6. What is actually retained? | On explicit per-assessment consent, history stores type, band, ruleset and timestamps with IDs. There is a 200-row cap and 30-day retention. Raw submissions are excluded. |
| 7. Why is an encrypted backup insufficient for erasure? | A valid older snapshot can contain deleted records. The restore process authenticates the archive and reconciles deletion records while the candidate is isolated. |
| 8. What happens if a deletion commit is interrupted? | The ledger and witness persist before PostgreSQL commits. A mismatch blocks erasure and restore. A PostgreSQL rollback can leave a conservative tombstone. |
| 9. Why did ML stay disabled? | Source and channel shifts undermined transfer. Selective recall and calibration missed release gates, and positive-only corpora cannot validate precision. |
| 10. What would you verify before launch? | On the actual target, verify trusted ingress, independent ledger and witness recovery, current signed receipt authorization, alert delivery, sustained load and preservation of acknowledged deletions during host loss. |

## Trade-offs and evidence

- **Simple serving path.** Rules are fast to explain and easy to reproduce. They miss unfamiliar phrasing and may flag legitimate requests. The application therefore reports evidence and limitations instead of certainty.
- **PostgreSQL as application state.** It provides shared sessions and transactional account operations without another datastore for login coordination. The private deployment still needs a separate erasure recovery path outside the DB rollback domain.
- **Fenced recovery.** An isolated restore and external authorization trade immediate availability for deletion integrity. Local two-replica Compose tests do not validate multi-host durability or operational recovery objectives.

[Product screenshots and audit](PRODUCT_REFINEMENT.md) · [ML research evidence](ML_EVALUATION.md) · [Recovery design](PHASE_7.md) · [Local performance evidence](PERFORMANCE.md)
