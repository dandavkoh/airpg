import { useTranslation } from 'react-i18next'

// symbol and text per type: never colour alone (frontend/AGENTS.md §8)
const SYMBOLS: Record<string, string> = { Active: '⚡', Passive: '◈', Triggered: '⟳' }

/** FP-034: an ability's type (Active/Passive/Triggered) as symbol and text, with its level. */
export function AbilityType({ type, level }: { type: string; level: number }) {
  const { t } = useTranslation()
  const name = type ? t(`abilities.types.${type}`, { defaultValue: type }) : t('abilities.untyped')
  return (
    <span className="flex items-baseline gap-1 text-sm text-text-muted">
      <span aria-hidden="true" data-testid="ability-type-symbol">
        {SYMBOLS[type] ?? '✧'}
      </span>
      {t('abilities.meta', { type: name, level })}
    </span>
  )
}
