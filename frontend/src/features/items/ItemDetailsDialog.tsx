import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { useSheet } from '../../api/queries/character'
import { useThing } from '../../api/queries/items'
import type { components } from '../../api/schema'
import { Picture } from '../../design/game/Picture'
import { bonusText, RarityBadge, rarityText } from '../../design/game/Rarity'
import { Dialog } from '../../design/primitives/Dialog'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Skeleton } from '../../design/primitives/Skeleton'
import { whole } from '../../lib/numbers'

type Thing = components['schemas']['Thing']
type StatusEffect = components['schemas']['StatusEffect']
type Row = [term: string, value: ReactNode]

const FLAGS = ['is_container', 'is_crafting_station', 'is_processing_station', 'is_salvageable', 'is_harvestable', 'is_vehicle'] as const

interface ItemDetailsDialogProps {
  campaignId: string
  thingId: string
  language: string
  onClose: () => void
}

/**
 * FP-157, FP-080 (legacy item tooltip with its stats): everything about a thing the player may see —
 * rarity, type, level, value, weight, slot, bonuses, effects and what it can be used for.
 */
export function ItemDetailsDialog({ campaignId, thingId, language, onClose }: ItemDetailsDialogProps) {
  const { t } = useTranslation()
  const view = useThing(campaignId, thingId)
  const thing = view.data?.thing
  return (
    <Dialog
      open
      onOpenChange={(next) => !next && onClose()}
      title={
        thing ? (
          <span lang={language} className={rarityText(thing.rarity)}>
            {thing.name}
          </span>
        ) : (
          t('items.details.title')
        )
      }
      closeLabel={t('ui.close')}
    >
      {view.isPending ? (
        <Skeleton lines={5} />
      ) : view.isError ? (
        <ErrorState error={view.error} onRetry={() => void view.refetch()} />
      ) : thing ? (
        <Details campaignId={campaignId} thing={thing} language={language} />
      ) : null}
    </Dialog>
  )
}

function Details({ campaignId, thing, language }: { campaignId: string; thing: Thing; language: string }) {
  const { t, i18n } = useTranslation()
  const ui = i18n.language
  const labels = useSheet(campaignId).data?.attributes ?? []
  const bonuses = bonusText(thing.attribute_bonuses, (id) => labels.find((line) => line.id === id)?.label ?? id)
  const flags = FLAGS.filter((flag) => thing[flag])
  const slots = thing.module_slots ?? []
  const optional: (Row | false | null | undefined | '')[] = [
    thing.item_type && [t('items.details.type'), <span lang={language}>{thing.item_type}</span>],
    thing.value != null && [t('items.details.value'), t('items.details.currency', { value: whole(thing.value, ui) })],
    thing.weight != null && [t('items.details.weight'), t('items.details.kilograms', { value: thing.weight })],
    thing.gear_slot && [t('items.details.slot'), t(`slots.${thing.gear_slot}`, { defaultValue: thing.gear_slot })],
    thing.implant_slot && [t('items.details.implant'), thing.implant_slot],
    thing.module_type && [t('items.details.module'), thing.module_type],
    slots.length > 0 && [t('items.details.moduleSlots'), whole(slots.length, ui)],
    bonuses && [t('items.details.bonuses'), bonuses],
  ]
  const rows: Row[] = [
    [t('items.details.kind'), t(`items.details.kinds.${thing.kind ?? 'item'}`)],
    [t('items.details.level'), whole(thing.level ?? 1, ui)],
    ...optional.filter((row): row is Row => Array.isArray(row)),
  ]
  return (
    <div className="flex flex-col gap-4 font-ui">
      <div className="flex flex-wrap items-center gap-3">
        <Picture kind="thing" id={thing.id} name={thing.name} imageId={thing.image_id} />
        {thing.rarity && <RarityBadge rarity={thing.rarity} />}
      </div>
      {thing.description && (
        <p lang={language} className="font-narrative">
          {thing.description}
        </p>
      )}
      {thing.properties && (
        <p lang={language}>
          <span className="font-semibold">{t('items.details.properties')}</span> {thing.properties}
        </p>
      )}
      <dl aria-label={t('items.details.values')} className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
        {rows.map(([term, value]) => (
          <div key={term} className="contents">
            <dt className="text-text-muted">{term}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <Effects title={t('items.details.onWearer')} effects={thing.effects_on_equipper ?? []} language={language} />
      <Effects title={t('items.details.onTarget')} effects={thing.effects_on_target ?? []} language={language} />
      {flags.length > 0 && (
        <p className="text-sm">{t('items.details.uses', { uses: flags.map((flag) => t(`items.details.flags.${flag}`)).join(', ') })}</p>
      )}
    </div>
  )
}

function Effects({ title, effects, language }: { title: string; effects: StatusEffect[]; language: string }) {
  if (effects.length === 0) return null
  return (
    <section aria-label={title}>
      <h3 className="font-semibold">{title}</h3>
      <ul className="flex flex-col gap-1">
        {effects.map((effect) => (
          <li key={effect.id} lang={language}>
            <span className="font-semibold">{effect.name}</span>: {effect.description}
          </li>
        ))}
      </ul>
    </section>
  )
}
