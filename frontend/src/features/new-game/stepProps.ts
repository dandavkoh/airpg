import type { Draft } from './draft'

/** What every step gets from the wizard. */
export interface StepProps {
  draft: Draft
  onChange: (draft: Draft) => void
  /** Translated 422 field errors by path (`name`, `character.attributes.strength`, …). */
  errors: Record<string, string>
  onErrors: (errors: Record<string, string>) => void
  focusHeading: boolean
}
