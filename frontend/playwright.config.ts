import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { defineConfig } from '@playwright/test'

const __dirname = path.dirname(fileURLToPath(import.meta.url))

const backendPort = Number(process.env.E2E_BACKEND_PORT || 18000)
const frontendPort = Number(process.env.E2E_FRONTEND_PORT || 15173)
const e2eUsername = process.env.ADMIN_USERNAME || 'admin'
const e2ePassword = process.env.ADMIN_PASSWORD || 'e2e-test-password'
const e2eJwtSecret = process.env.JWT_SECRET || 'e2e-test-jwt-secret-key-at-least-32-bytes'
const e2eDbUrl =
  process.env.E2E_DATABASE_URL ||
  `sqlite:///${path.resolve(__dirname, '../backend/data/e2e_test.db')}`

export default defineConfig({
  testDir: './e2e',
  timeout: 30000,
  retries: 1,
  use: {
    baseURL: `http://127.0.0.1:${frontendPort}`,
    headless: true,
  },
  webServer: [
    {
      command: `cd ../backend && PY="$( [ -f .venv/bin/python ] && echo .venv/bin/python || echo python3 )" && $PY -m uvicorn app.main:app --host 127.0.0.1 --port ${backendPort}`,
      port: backendPort,
      timeout: 30000,
      reuseExistingServer: false,
      env: {
        ...process.env,
        ADMIN_USERNAME: e2eUsername,
        ADMIN_PASSWORD: e2ePassword,
        JWT_SECRET: e2eJwtSecret,
        DATABASE_URL: e2eDbUrl,
      },
    },
    {
      command: `npx vite --host 127.0.0.1 --port ${frontendPort} --strictPort`,
      port: frontendPort,
      timeout: 15000,
      reuseExistingServer: false,
      env: {
        ...process.env,
        VITE_API_PROXY_TARGET: `http://127.0.0.1:${backendPort}`,
      },
    },
  ],
})
