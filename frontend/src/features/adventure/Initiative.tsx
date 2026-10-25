import { useTranslation } from 'react-i18next'
import type { SceneView } from '../../api/queries/adventure'
import type { components } from '../../api/schema'
import { Badge } from '../../design/primitives/Badge'
import type { NameOf } from './describeChange'

type Combat = NonNullable<SceneView['combat']>
type Combatant = components['schemas']['Combatant']
type InitiativeRecord = components['schemas']['InitiativeRecord']

const signed = (value: number) => (value < 0 ? `− ${-value}` : `+ ${value}`)

/** The initiative roll as sent: every d20 (two with advantage or disadvantage) and the modifier. */
function Roll({ combatant }: { combatant: Combatant }) {
  const { t } = useTranslation()
  return (
    <span className="text-sm text-text-muted">
      {t('adventure.initiative.roll', { dice: combatant.dice.join(' / '), modifier: signed(combatant.modifier) })}
      {combatant.edge && <> · {t(`adventure.edge.${combatant.edge}`)}</>}
    </span>
  )
}

interface TrackerProps {
  combat: Combat
  playerId: string
  nameOf: NameOf
  /** Who cannot act (dead, incapacitated), as the scene shows them. */
  down: ReadonlySet<string>
}

/** §14.1: the initiative order of the running fight; between two actions it is always the player's turn. */
export function InitiativeTracker({ combat, playerId, nameOf, down }: TrackerProps) {
  const { t } = useTranslation()
  return (
    <section
      aria-label={t('adventure.initiative.order')}
      className="flex flex-col gap-2 rounded-lg border border-status-danger bg-surface-raised p-3"
    >
      <div className="flex items-center justify-between gap-2">
        <Badge tone="danger" icon="⚔">
          {t('adventure.scene.inCombat')}
        </Badge>
        <span className="text-sm font-semibold">{t('adventure.initiative.round', { round: combat.round })}</span>
      </div>
      <ol className="flex flex-col gap-1">
        {combat.order.map((c) => {
          const you = c.actor_id === playerId
          const isDown = down.has(c.actor_id)
          return (
            <li
              key={c.actor_id}
              aria-current={you ? 'step' : undefined}
              className={`flex items-center gap-2 rounded-sm px-2 py-1 ${you ? 'border-s-4 border-accent-action font-semibold' : 'border-s-4 border-transparent'} ${isDown ? 'opacity-60' : ''}`}
            >
              <span className="w-8 text-end font-display text-lg text-accent-action">{c.initiative}</span>
              <span className="min-w-0 grow truncate">
                {you ? t('adventure.initiative.you', { name: nameOf(c.actor_id) }) : nameOf(c.actor_id)}
              </span>
              {c.surprised && <Badge tone="warning">{t('adventure.initiative.surprised')}</Badge>}
              {isDown && <Badge tone="neutral">{t('adventure.initiative.down')}</Badge>}
            </li>
          )
        })}
      </ol>
      {combat.readied && (
        <p className="text-sm text-text-muted">{t('adventure.initiative.readied', { trigger: combat.readied.trigger })}</p>
      )}
    </section>
  )
}

interface CardProps {
  initiative: InitiativeRecord
  outpaced: boolean
  nameOf: NameOf
}

/** §14.1: the fight starts — everyone's initiative roll and, for an ambush, stealth against passive perception. */
export function InitiativeCard({ initiative, outpaced, nameOf }: CardProps) {
  const { t } = useTranslation()
  const { ambush } = initiative
  const title = ambush ? t('adventure.initiative.ambush') : t('adventure.initiative.title')
  return (
    <section
      aria-label={title}
      className="flex flex-col gap-3 rounded-lg border border-border-strong bg-surface-raised p-4 font-ui text-text-primary shadow-raised"
    >
      <p className="font-display text-xl">{title}</p>
      {ambush && (
        <ul className="flex flex-col gap-1 text-sm">
          {ambush.stealth.map((s) => (
            <li key={s.actor_id}>{t('adventure.initiative.stealth', { name: nameOf(s.actor_id), die: s.die, total: s.total })}</li>
          ))}
          {ambush.notices.map((n) => (
            <li key={n.actor_id}>
              {t(n.surprised ? 'adventure.initiative.caught' : 'adventure.initiative.noticed', {
                name: nameOf(n.actor_id),
                passive: n.passive_perception,
              })}
            </li>
          ))}
        </ul>
      )}
      <ol className="flex flex-col gap-1">
        {initiative.order.map((c) => (
          <li key={c.actor_id} className="flex flex-wrap items-baseline gap-2">
            <span className="w-8 text-end font-display text-lg text-accent-action">{c.initiative}</span>
            <span className="font-semibold">{nameOf(c.actor_id)}</span>
            <Roll combatant={c} />
            {c.surprised && <Badge tone="warning">{t('adventure.initiative.surprised')}</Badge>}
          </li>
        ))}
      </ol>
      {outpaced && (
        <p role="status" className="text-sm font-semibold text-status-warning">
          {t('adventure.initiative.outpaced')}
        </p>
      )}
    </section>
  )
}
