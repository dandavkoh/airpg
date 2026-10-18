import { ESLint } from 'eslint'
import { describe, expect, test } from 'vitest'

const LINT_TIMEOUT_MS = 30_000

const lint = async (code: string) => {
  const [result] = await new ESLint().lintText(code, { filePath: 'src/app/Probe.tsx' })
  return (result?.messages ?? []).filter((m) => m.ruleId === 'no-restricted-syntax').length
}

// the first ESLint start (type-aware config) takes seconds while the whole suite runs in parallel
describe('lint rule against hard-coded UI text', { timeout: LINT_TIMEOUT_MS }, () => {
  test('[NF-12] flags JSX text and literal labels', async () => {
    expect(await lint('export const A = () => <p>Hello</p>\n')).toBe(1)
    expect(await lint('export const A = () => <img alt="Logo" src="x" />\n')).toBe(1)
    expect(await lint('export const A = () => <button aria-label="Close" />\n')).toBe(1)
    expect(await lint('export const A = () => <input placeholder="Name" />\n')).toBe(1)
  })

  test('[NF-12] allows translated text, class names and punctuation', async () => {
    const code = [
      "import { useTranslation } from 'react-i18next'",
      'export const A = () => {',
      '  const { t } = useTranslation()',
      '  return <p className="p-2" title={t("x")}>{t("y")} · 42</p>',
      '}',
      '',
    ].join('\n')
    expect(await lint(code)).toBe(0)
  })
})
