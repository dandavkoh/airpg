import { useId, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { useEquip, type CharacterSheet } from '../../api/queries/character'
import { Badge } from '../../design/primitives/Badge'
import { Button } from '../../design/primitives/Button'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Panel } from '../../design/primitives/Panel'
import { refusalCode } from '../../lib/numbers'
import { ItemName } from '../../design/game/ItemName'
import { bonusText, RarityBadge } from '../../design/game/Rarity'
import { ItemActions } from './ItemActions'
import { useSearchParams } from 'react-router'
import { withItemDialog } from '../../lib/itemDialogs'

type Slot = CharacterSheet['gear'][number]
type Line = CharacterSheet['inventory'][number]

interface EquipmentProps {
  campaignId: string
  sheet: CharacterSheet
  language: string
  /** Another character's things: shown, not handled. */
  readOnly?: boolean
}

/** FP-042, FP-043: what is worn where, and what is carried; every action is a button (no drag-and-drop). */
export function Equipment({ campaignId, sheet, language, readOnly = false }: EquipmentProps) {
  const { t } = useTranslation()
  const equip = useEquip(campaignId)
  const slotLabel = (id: string) =>
    t(`slots.${id}`, { defaultValue: sheet.gear.find((slot) => slot.id === id)?.label ?? id })
  const thingOf = (id: string) => sheet.inventory.find((line) => line.thing.id === id)?.thing
  const nameOf = (id: string) => thingOf(id)?.name ?? id
  const attributeLabel = (id: string) => sheet.attributes.find((line) => line.id === id)?.label ?? id
  const act = (request: Parameters<typeof equip.mutate>[0]) => !equip.isPending && equip.mutate(request)
  const installed = new Set(sheet.inventory.flatMap((line) => line.thing.installed_module_ids ?? []))

  return (
    <>
      <Panel heading={t('character.gear.title')}>
        <ul className="grid gap-x-6 gap-y-1 font-ui sm:grid-cols-2">
          {sheet.gear.map((slot) => (
            <li key={slot.id} className="flex min-h-11 items-center justify-between gap-2">
              <span>
                <span className="text-sm text-text-muted">{slotLabel(slot.id)}</span>{' '}
                {slot.item_id ? (
                  <ItemName id={slot.item_id} label={nameOf(slot.item_id)} rarity={thingOf(slot.item_id)?.rarity} language={language} className="font-semibold" />
                ) : (
                  <span className="text-text-muted">{t('character.gear.empty')}</span>
                )}
              </span>
              {slot.item_id && !readOnly && (
                <Button
                  variant="ghost"
                  aria-label={t('character.gear.unequipItem', { name: nameOf(slot.item_id) })}
                  onClick={() => act({ item_id: slot.item_id ?? '', wear: false })}
                >
                  {t('character.gear.unequip')}
                </Button>
              )}
            </li>
          ))}
        </ul>
      </Panel>
      <Panel heading={t('character.inventory.title')}>
        <p className="mb-3 font-ui">{t('character.inventory.currency', { count: sheet.player.currency })}</p>
        {equip.isError && <EquipError error={equip.error} name={nameOf(equip.variables?.item_id ?? '')} />}
        {sheet.inventory.length === 0 ? (
          <p className="text-text-muted">{t('character.inventory.empty')}</p>
        ) : (
          <ul className="flex flex-col gap-3">
            {/* FP-180: installed modules show under their base item, not as loose things */}
            {sheet.inventory.filter((line) => !installed.has(line.thing.id)).map((line) => (
              <Item
                key={line.thing.id}
                line={line}
                slots={sheet.gear.filter((slot) => slot.type === line.thing.gear_slot)}
                slotLabel={slotLabel}
                attributeLabel={attributeLabel}
                language={language}
                readOnly={readOnly}
                modules={(line.thing.installed_module_ids ?? []).map(nameOf)}
                actions={readOnly || line.slots.length > 0 ? null : <ItemActions campaignId={campaignId} sheet={sheet} line={line} language={language} />}
                onEquip={(slot) => act({ item_id: line.thing.id, slot, wear: true })}
                onUnequip={() => act({ item_id: line.thing.id, wear: false })}
              />
            ))}
          </ul>
        )}
      </Panel>
    </>
  )
}

interface ItemProps {
  line: Line
  /** Slots of the item's slot type, as the backend names them; empty when it cannot be worn. */
  slots: Slot[]
  slotLabel: (id: string) => string
  attributeLabel: (id: string) => string
  language: string
  readOnly: boolean
  /** Names of installed modules (FP-180). */
  modules: string[]
  /** FP-081: drop, give, split, merge … for things carried, not worn. */
  actions: ReactNode
  onEquip: (slot: string | null) => void
  onUnequip: () => void
}

function Item({ line, slots, slotLabel, attributeLabel, language, readOnly, modules, actions, onEquip, onUnequip }: ItemProps) {
  const [, setParams] = useSearchParams()
  const moduleSlots = line.thing.module_slots ?? []
  const { t } = useTranslation()
  const selectId = useId()
  const [slot, setSlot] = useState('')
  const { thing } = line
  const worn = line.slots.length > 0
  const bonuses = bonusText(thing.attribute_bonuses, attributeLabel)
  return (
    <li>
      <div className="flex flex-col gap-2 rounded-md border border-border-subtle p-3" role="group" aria-label={t('items.stack', { name: thing.name, count: line.count })}>
      <div className="flex flex-wrap items-baseline gap-2">
        <ItemName
          id={thing.id}
          label={t('character.inventory.item', { name: thing.name, count: line.count })}
          rarity={thing.rarity}
          language={language}
          className="font-semibold"
        />
        <RarityBadge rarity={thing.rarity} />
        {worn && (
          <Badge tone="success" icon="⛨">
            {t('character.inventory.worn', { slots: line.slots.map(slotLabel).join(', ') })}
          </Badge>
        )}
      </div>
      {bonuses && <p className="text-sm">{t('items.bonuses', { bonuses })}</p>}
      {modules.length > 0 && (
        <p lang={language} className="text-sm">
          {t('items.workbench.installed', { names: modules.join(', ') })}
        </p>
      )}
      {moduleSlots.length > 0 && !readOnly && (
        <div>
          <Button variant="secondary" onClick={() => setParams((current) => withItemDialog(current, { workbench: thing.id }))}>
            {t('items.workbench.open', { used: modules.length, total: moduleSlots.length })}
          </Button>
        </div>
      )}
      {(thing.short_description || thing.description) && (
        <p lang={language} className="text-sm">
          {thing.short_description || thing.description}
        </p>
      )}
      {!readOnly && (
        <div className="flex flex-wrap items-center gap-2">
          {worn ? (
            <Button variant="secondary" onClick={onUnequip}>
              {t('character.gear.unequip')}
            </Button>
          ) : (
            thing.gear_slot && (
              <>
                {slots.length > 1 && (
                  <>
                    <label htmlFor={selectId} className="text-sm">
                      {t('character.inventory.slot')}
                    </label>
                    <select
                      id={selectId}
                      value={slot}
                      onChange={(event) => setSlot(event.target.value)}
                      className="min-h-11 rounded-md border border-border-strong bg-surface-raised px-2 font-ui"
                    >
                      <option value="">{t('character.inventory.anySlot')}</option>
                      {slots.map((s) => (
                        <option key={s.id} value={s.id}>
                          {slotLabel(s.id)}
                        </option>
                      ))}
                    </select>
                  </>
                )}
                <Button onClick={() => onEquip(slot || null)} aria-label={t('character.inventory.equipItem', { name: thing.name })}>
                  {t('character.inventory.equip')}
                </Button>
              </>
            )
          )}
        </div>
      )}
      {actions}
      </div>
    </li>
  )
}

/** A refused equip (422) says why by its rule code (`incompatible_slot`, `not_equippable` …). */
function EquipError({ error, name }: { error: Error; name: string }) {
  const { t } = useTranslation()
  const code = refusalCode(error)
  if (!code) return <ErrorState error={error} />
  return (
    <p role="alert" className="mb-3 font-semibold text-status-danger">
      {t(`character.equipRefused.${code}`, { name, defaultValue: t('errors.invalid_action') })}
    </p>
  )
}
