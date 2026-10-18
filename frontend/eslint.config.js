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
)
