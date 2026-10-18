import { ESLint } from 'eslint'
import { describe, expect, test } from 'vitest'

const LINT_TIMEOUT_MS = 30_000

const lint = async (code: string, filePath = 'src/design/primitives/Probe.tsx') => {
  const [result] = await new ESLint().lintText(code, { filePath })
  return (result?.messages ?? []).filter((m) => m.ruleId === 'no-restricted-syntax').length
}

// the first ESLint start (type-aware config) takes seconds while the whole suite runs in parallel
describe('lint rule against colour values and theme names in components', { timeout: LINT_TIMEOUT_MS }, () => {
  test('[NF-15] flags colour values and theme names outside src/themes', async () => {
    expect(await lint("export const c = '#ff00aa'\n")).toBe(1)
    expect(await lint('export const A = () => <p className="bg-[#123456]" />\n')).toBe(1)
    expect(await lint("export const c = 'rgb(0 0 0 / 0.5)'\n")).toBe(1)
    expect(await lint('export const c = `oklch(${1} 0 0)`\n')).toBe(1)
    expect(await lint("export const t = 'cyberpunk'\n")).toBe(1)
    expect(await lint("export const on = theme === 'fantasy'\n")).toBe(1)
  })

  test('[NF-15] allows token classes, anchors and colour values inside a theme folder', async () => {
    expect(await lint('export const A = () => <a href="#main" className="bg-accent-action text-text-on-accent" />\n')).toBe(0)
    expect(await lint("export const c = '#ff00aa'\nexport const t = 'cyberpunk'\n", 'src/themes/cyberpunk/theme.ts')).toBe(0)
  })
})
