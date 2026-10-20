// Lighthouse on the production build (F8): starts the E2E backend with the fake AI and `vite preview`,
// creates a campaign and audits its adventure view with an empty cache, desktop and mobile.
// Run `npm run build` first. Fails when the LCP of the adventure view on the desktop preset reaches the
// budget (roadmap F8; the app runs locally for one player). The mobile preset (simulated slow 4G, 4× CPU)
// is reported, not gated: docs/roadmap/frontend.md F8 "Ergebnis".
import { spawn } from 'node:child_process'
import { mkdirSync, mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { chromium } from '@playwright/test'
import lighthouse from 'lighthouse'
import desktop from 'lighthouse/core/config/desktop-config.js'

const LCP_BUDGET_MS = 2500
const BACKEND_PORT = 8766 // not the E2E ports, so a running E2E suite is not disturbed
const PREVIEW_PORT = 4174
const DEBUG_PORT = 9223
const base = `http://127.0.0.1:${PREVIEW_PORT}`
const dir = mkdtempSync(join(tmpdir(), 'ai-rpg-lighthouse-'))

const servers = [
  spawn('uv', ['run', 'python', '-m', 'tests.e2e_server', '--write-script'], {
    cwd: '../backend',
    stdio: ['ignore', 'ignore', 'inherit'], // request logs would drown the table
    env: {
      ...process.env,
      APP_ENV: 'test',
      AI_FAKE_SCRIPT: join(dir, 'fake-ai.json'),
      DATA_DIR: join(dir, 'data'),
      ALLOWED_ORIGINS: base,
      E2E_BACKEND_PORT: String(BACKEND_PORT),
    },
  }),
  spawn('npx', ['vite', 'preview', '--port', String(PREVIEW_PORT), '--strictPort'], {
    stdio: 'inherit',
    env: { ...process.env, BACKEND_URL: `http://127.0.0.1:${BACKEND_PORT}` },
  }),
]

/** @param {string} url */
async function waitFor(url) {
  for (let i = 0; i < 120; i += 1) {
    const ok = await fetch(url).then((r) => r.ok, () => false)
    if (ok) return
    await new Promise((resolve) => setTimeout(resolve, 500))
  }
  throw new Error(`${url} did not come up`)
}

const REPORTS = 'test-results/lighthouse' // full reports for the details (gitignored)
mkdirSync(REPORTS, { recursive: true })

/** @param {string} name @param {string} url @param {import('lighthouse').Config | undefined} config */
async function audit(name, url, config) {
  const result = await lighthouse(url, { port: DEBUG_PORT, output: 'json', logLevel: 'error' }, config)
  if (!result) throw new Error(`no Lighthouse result for ${url}`)
  const { lhr } = result
  writeFileSync(join(REPORTS, `${name.replace(/\W+/g, '-')}.json`), JSON.stringify(lhr))
  /** @param {string} id */
  const ms = (id) => Math.round(lhr.audits[id]?.numericValue ?? 0)
  return {
    performance: Math.round((lhr.categories.performance?.score ?? 0) * 100),
    accessibility: Math.round((lhr.categories.accessibility?.score ?? 0) * 100),
    bestPractices: Math.round((lhr.categories['best-practices']?.score ?? 0) * 100),
    lcpMs: ms('largest-contentful-paint'),
    fcpMs: ms('first-contentful-paint'),
    tbtMs: ms('total-blocking-time'),
    cls: Number((lhr.audits['cumulative-layout-shift']?.numericValue ?? 0).toFixed(3)),
  }
}

let failed = false
const browser = await chromium.launch({ args: [`--remote-debugging-port=${DEBUG_PORT}`] })
try {
  await waitFor(`${base}/api/v1/health`)
  const created = await fetch(`${base}/api/v1/campaigns`, {
    method: 'POST',
    headers: { 'content-type': 'application/json', origin: base },
    body: JSON.stringify({
      name: 'Lighthouse',
      world_profile_id: 'frontier-fantasy',
      character: { name: 'Ash', class_name: 'Ranger', attributes: { dexterity: 13 } },
      seed: 11,
    }),
  })
  if (created.status !== 201) throw new Error(`new game: ${created.status} ${await created.text()}`)
  const { campaign } = await created.json()
  const pages = { campaigns: `${base}/`, adventure: `${base}/campaigns/${campaign.id}` }
  /** @type {Record<string, Awaited<ReturnType<typeof audit>>>} */
  const results = {}
  for (const [name, url] of Object.entries(pages)) {
    results[`${name} (desktop)`] = await audit(`${name}-desktop`, url, desktop)
    results[`${name} (mobile)`] = await audit(`${name}-mobile`, url, undefined) // Lighthouse default: mobile, simulated slow 4G
  }
  console.table(results)
  const lcp = results['adventure (desktop)']?.lcpMs ?? Infinity
  if (lcp >= LCP_BUDGET_MS) {
    console.error(`LCP of the adventure view (desktop) is ${lcp} ms, budget ${LCP_BUDGET_MS} ms`)
    failed = true
  }
} finally {
  await browser.close()
  for (const server of servers) server.kill()
}
process.exit(failed ? 1 : 0)
