import { useTranslation } from 'react-i18next'
import type { components } from '../../api/schema'
import { DiceReveal } from '../../design/effects/DiceReveal'
import { Badge } from '../../design/primitives/Badge'
import type { NameOf } from './describeChange'

type AttackOutcome = components['schemas']['AttackOutcome']

/**
 * FP-095: one attack as the backend resolved it — die, hit total against the target number, defense,
 * hit or miss, damage and the target's health left. Every number is shown unchanged.
 */
export function AttackCard({ attack, nameOf }: { attack: AttackOutcome; nameOf: NameOf }) {
  const { t, i18n } = useTranslation()
  const { result } = attack
  const number = (value: number) => new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 2 }).format(value)
  const label = t('adventure.attack.label', { attacker: nameOf(attack.attacker_id), target: nameOf(attack.target_id) })
  return (
    <section
      aria-label={label}
      className="flex flex-wrap items-center gap-4 rounded-lg border border-border-strong bg-surface-raised p-4 font-ui text-text-primary shadow-raised"
    >
      <div className="flex flex-col items-center">
        <span className="text-xs text-text-muted">{t('adventure.roll.die')}</span>
        <DiceReveal className="font-display text-4xl text-accent-action">
          <span data-testid="attack-die">{result.die}</span>
        </DiceReveal>
        {attack.dice.length > 1 && (
          <span className="text-xs text-text-muted" data-testid="attack-dice">
            {t('adventure.attack.dice', { dice: attack.dice.join(' / ') })}
          </span>
        )}
      </div>
      <div className="flex min-w-0 flex-col gap-2">
        <p className="font-semibold">{label}</p>
        {attack.area && (
          <p className="text-sm text-text-muted">
            {attack.position
              ? t('adventure.attack.areaAt', { position: t(`adventure.attack.position.${attack.position}`) })
              : t('adventure.attack.area')}
          </p>
        )}
        <dl className="grid grid-cols-[auto_auto] gap-x-3 gap-y-1 text-sm">
          <dt className="text-text-muted">{t('adventure.attack.hitTotal')}</dt>
          <dd className="font-semibold">{number(result.hit_total)}</dd>
          <dt className="text-text-muted">{t('adventure.attack.toHit')}</dt>
          <dd>{number(result.hit_dc)}</dd>
          <dt className="text-text-muted">{t('adventure.attack.defense')}</dt>
          <dd>{number(result.defense)}</dd>
          {result.hit && (
            <>
              <dt className="text-text-muted">{t('adventure.attack.damage')}</dt>
              <dd className="font-semibold">{number(result.damage)}</dd>
            </>
          )}
          {result.remaining_health != null && (
            <>
              <dt className="text-text-muted">{t('adventure.attack.healthLeft')}</dt>
              <dd>{number(result.remaining_health)}</dd>
            </>
          )}
        </dl>
      </div>
      <div className="flex flex-wrap gap-2">
        <Badge tone={result.hit ? 'success' : 'neutral'} icon={result.hit ? '✔' : '✕'}>
          {result.hit ? t('adventure.attack.hit') : t('adventure.attack.miss')}
        </Badge>
        {attack.edge && (
          <Badge tone={attack.edge === 'advantage' ? 'info' : 'warning'} icon={attack.edge === 'advantage' ? '▲' : '▼'}>
            {t(`adventure.edge.${attack.edge}`)}
          </Badge>
        )}
        {result.defeated && (
          <Badge tone="danger" icon="☠">
            {t('adventure.attack.defeated')}
          </Badge>
        )}
      </div>
    </section>
  )
}
