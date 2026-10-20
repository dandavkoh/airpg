import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { defineConfig, devices } from '@playwright/test'

// E2E runs against the real backend with the fake AI (architecture §14), on its own ports so a
// running dev setup is never reused. Fresh data per run; workers inherit the main process env.
const BACKEND_PORT = 8765
const FRONTEND_PORT = 5174
// E2E_BASE_URL: run against an already running stack instead (Docker, compose.e2e.yaml; I1)
const external = process.env.E2E_BASE_URL
const frontend = external ?? `http://127.0.0.1:${FRONTEND_PORT}`
process.env.E2E_DIR ??= mkdtempSync(join(tmpdir(), 'ai-rpg-e2e-'))
const dir = process.env.E2E_DIR

export default defineConfig({
  testDir: 'e2e',
  // ponytail: one worker, because the fake AI answers in script order and parallel new games would interleave
  workers: 1,
  use: { baseURL: frontend },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: external
    ? []
    : [
        {
          command: 'uv run python -m tests.e2e_server --write-script',
          cwd: '../backend',
          url: `http://127.0.0.1:${BACKEND_PORT}/api/v1/health`,
          reuseExistingServer: false,
          env: {
            APP_ENV: 'test',
            AI_FAKE_SCRIPT: join(dir, 'fake-ai.json'),
            DATA_DIR: join(dir, 'data'),
            ALLOWED_ORIGINS: frontend,
            E2E_BACKEND_PORT: String(BACKEND_PORT),
          },
        },
        {
          command: `npm run dev -- --port ${FRONTEND_PORT} --strictPort`,
          url: frontend,
          reuseExistingServer: false,
          env: { BACKEND_URL: `http://127.0.0.1:${BACKEND_PORT}` },
        },
      ],
})
