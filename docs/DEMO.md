# Demo

1. Open the local dashboard and select **Use example** in Message mode. Submit it and inspect the urgency and credential indicators.
2. Switch to URL mode and load the reserved example. Confirm that the assessment explains the text before @, nonstandard port, and plain HTTP. The input remains text.
3. Run another analysis with history enabled. Clear history and confirm the list empties.
4. In an assessment, open feedback, choose a reason, and submit after granting consent. Only the reason and analysis ID are sent.
5. Inspect `/api/v1/model/info` and the offline evaluation report. Explain why the production analyzer displays a rule band without probability.
