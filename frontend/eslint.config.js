import { readdirSync } from 'node:fs'
import js from '@eslint/js'
import reactHooks from 'eslint-plugin-react-hooks'
import globals from 'globals'
import tseslint from 'typescript-eslint'

/**
 * UI text comes from i18n only (frontend/AGENTS.md §1a): no JSX text, no literal labels.
 * @type {import('eslint').Linter.RuleEntry}
 */
export const noHardcodedUiText = [
  'error',
  { selector: 'JSXText[value=/\\p{L}/u]', message: 'UI text must come from i18n (t()).' },
  {
    selector:
      'JSXAttribute[name.name=/^(aria-label|aria-description|title|alt|placeholder)$/] > Literal',
    message: 'UI text must come from i18n (t()).',
  },
]

/** Registered theme folders: their names must not leak into components (F-05, frontend/AGENTS.md §4). */
const themeIds = readdirSync(new URL('./src/themes', import.meta.url), { withFileTypes: true })
  .filter((entry) => entry.isDirectory())
  .map((entry) => entry.name)

// hex literal, Tailwind arbitrary colour, or a CSS colour function
const COLOR = String.raw`^#[0-9a-fA-F]{3,8}$|\[#|\b(rgba?|hsla?|hwb|lab|lch|oklab|oklch|color-mix)\(`

/**
 * Components use semantic tokens only: no colour values, no theme names. Themes live in src/themes.
 * @param {readonly string[]} ids
 */
export const noThemeLiterals = (ids) => [
  { selector: `Literal[value=/${COLOR}/]`, message: 'Use a semantic token class, not a colour value.' },
  { selector: `TemplateElement[value.raw=/${COLOR}/]`, message: 'Use a semantic token class, not a colour value.' },
  ...(ids.length === 0
    ? []
    : [
        {
          selector: `Literal[value=/\\b(${ids.join('|')})\\b/]`,
          message: 'Components must not know theme names; read the active theme from useTheme().',
        },
      ]),
]

export default tseslint.config(
  { ignores: ['dist', 'coverage', 'playwright-report', 'test-results', 'src/api/schema.d.ts'] },
  js.configs.recommended,
  ...tseslint.configs.strict,
  {
    languageOptions: { globals: { ...globals.browser, ...globals.node } },
    plugins: { 'react-hooks': reactHooks },
    rules: {
      ...reactHooks.configs.recommended.rules,
      'no-restricted-syntax': noHardcodedUiText,
    },
  },
  {
    files: ['src/**/*.{ts,tsx}'],
    ignores: ['src/themes/**'],
    rules: { 'no-restricted-syntax': [...noHardcodedUiText, ...noThemeLiterals(themeIds)] },
  },
  {
    // test fixtures are not product UI: literal labels are fine there, colour values and theme names are not
    files: ['src/**/*.test.{ts,tsx}'],
    rules: { 'no-restricted-syntax': ['error', ...noThemeLiterals(themeIds)] },
  },
)
