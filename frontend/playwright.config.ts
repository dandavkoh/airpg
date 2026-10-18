import { defineConfig, devices } from '@playwright/test'

// ponytail: serves the dev build only; E2E against the real backend with the fake AI joins in F2.
export default defineConfig({
  testDir: 'e2e',
  use: { baseURL: 'http://127.0.0.1:5173' },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: { command: 'npm run dev -- --strictPort', url: 'http://127.0.0.1:5173', reuseExistingServer: true },
})
