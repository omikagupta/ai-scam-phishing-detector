# 80-second demo

Start from the repository root and open the [loopback dashboard](http://127.0.0.1:8080/).

```sh
docker compose up --build --wait
uv run --project backend --locked python scripts/smoke.py
```

| Time | On screen |
|---|---|
| 0–12 s | Introduce Signal Check as a rule-based screening tool. Point out that submitted URLs stay inactive and low risk cannot establish safety. |
| 12–32 s | In **Message** mode, select **Use example**, then **Analyze message**. Show the time-pressure and account-request headings, their explanations, and the suggested next step. |
| 32–52 s | Switch to **URL**, load the reserved example, and select **Analyze URL**. Explain the address structure before the `@`, explicit HTTP, and the unusual port. |
| 52–68 s | Open **How to interpret this result**. Show the ruleset and explain what the bands mean. Enable **Session history**, run one more example, and clear the stored band. |
| 68–80 s | Show the [offline evaluation](ML_EVALUATION.md). Explain that transfer results vary by corpus and that the running app has ML inference and confidence disabled. |

To capture the desktop and mobile screenshots from the running Compose app, run `npm ci`, `npx playwright install chromium`, and `node scripts/capture.mjs` from the frontend directory. The script submits only the built-in examples.
