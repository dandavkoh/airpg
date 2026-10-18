import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useEquip, type CharacterSheet } from '../../api/queries/character'
import { Badge } from '../../design/primitives/Badge'
import { Button } from '../../design/primitives/Button'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Panel } from '../../design/primitives/Panel'
import { refusalCode } from './numbers'

type Slot = CharacterSheet['gear'][number]
type Line = CharacterSheet['inventory'][number]

interface EquipmentProps {
  campaignId: string
  sheet: CharacterSheet
  language: string
}

/** FP-042, FP-043: what is worn where, and what is carried; every action is a button (no drag-and-drop). */
export function Equipment({ campaignId, sheet, language }: EquipmentProps) {
  const { t } = useTranslation()
  const equip = useEquip(campaignId)
  const slotLabel = (id: string) =>
    t(`slots.${id}`, { defaultValue: sheet.gear.find((slot) => slot.id === id)?.label ?? id })
  const nameOf = (id: string) => sheet.inventory.find((line) => line.thing.id === id)?.thing.name ?? id
  const act = (request: Parameters<typeof equip.mutate>[0]) => !equip.isPending && equip.mutate(request)

  return (
    <>
      <Panel heading={t('character.gear.title')}>
        <ul className="grid gap-x-6 gap-y-1 font-ui sm:grid-cols-2">
          {sheet.gear.map((slot) => (
            <li key={slot.id} className="flex min-h-11 items-center justify-between gap-2">
              <span>
                <span className="text-sm text-text-muted">{slotLabel(slot.id)}</span>{' '}
                {slot.item_id ? (
                  <span lang={language} className="font-semibold">
                    {nameOf(slot.item_id)}
                  </span>
                ) : (
                  <span className="text-text-muted">{t('character.gear.empty')}</span>
                )}
              </span>
              {slot.item_id && (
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
            {sheet.inventory.map((line) => (
              <Item
                key={line.thing.id}
                line={line}
                slots={sheet.gear.filter((slot) => slot.type === line.thing.gear_slot)}
                slotLabel={slotLabel}
                language={language}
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
  language: string
  onEquip: (slot: string | null) => void
  onUnequip: () => void
}

function Item({ line, slots, slotLabel, language, onEquip, onUnequip }: ItemProps) {
  const { t } = useTranslation()
  const selectId = useId()
  const [slot, setSlot] = useState('')
  const { thing } = line
  const worn = line.slots.length > 0
  return (
    <li className="flex flex-col gap-2 rounded-md border border-border-subtle p-3">
      <div className="flex flex-wrap items-baseline gap-2">
        <span lang={language} className="font-semibold">
          {t('character.inventory.item', { name: thing.name, count: line.count })}
        </span>
        {worn && (
          <Badge tone="success" icon="⛨">
            {t('character.inventory.worn', { slots: line.slots.map(slotLabel).join(', ') })}
          </Badge>
        )}
      </div>
      {(thing.short_description || thing.description) && (
        <p lang={language} className="text-sm">
          {thing.short_description || thing.description}
        </p>
      )}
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
