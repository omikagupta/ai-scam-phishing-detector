# Reproduce the demo

From the root with Docker running:

```sh
docker compose up --build --wait
uv run --project backend --locked python scripts/smoke.py
```

1. Open [the local dashboard](http://127.0.0.1:8080/). Select **Use example**, then **Analyze message**. Review the urgency and credential warnings.
2. Switch to URL mode and load its reserved example. Verify the warning about text before @ and review the HTTP and port indicators.
3. Enable history, start another analysis, and then clear history. Changing the draft invalidates the displayed result.
4. Choose a category under **Report an incorrect assessment** and deliberately check consent. Feedback is accepted once per recent assessment and does not enter training.
5. Inspect the model-info response and compare the deployed rule cutoff with the offline research report.

To reproduce the screenshots after starting Compose, run `npm ci`, `npx playwright install chromium`, and `node scripts/capture.mjs` from the frontend directory. The two screenshots use the same reserved examples and are captured from the running app.
