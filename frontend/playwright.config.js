import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './tests',
  use: { baseURL: 'http://127.0.0.1:4173' },
  webServer: [
    {
      command: 'uv run --project ../backend --locked python -m uvicorn detector.api:app --app-dir ../backend --no-access-log',
      url: 'http://127.0.0.1:8000/health/ready',
    },
    {
      command: 'npm run dev -- --host 127.0.0.1 --port 4173 --strictPort',
      url: 'http://127.0.0.1:4173',
    },
  ],
})
