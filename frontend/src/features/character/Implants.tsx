import { useTranslation } from 'react-i18next'
import { useScene } from '../../api/queries/adventure'
import { useSetImplant, type CharacterSheet } from '../../api/queries/character'
import { Button } from '../../design/primitives/Button'
import { Panel } from '../../design/primitives/Panel'
import { RefusalError } from '../../design/primitives/RefusalError'

interface ImplantsProps {
  campaignId: string
  sheet: CharacterSheet
  language: string
  readOnly: boolean
}

/**
 * FP-181: body slots apart from gear. Implanted items stay in the inventory; carried items with an implant
 * slot can go in. Slot, duplicates and capacity are checked by the backend (422 `slots_full` …).
 */
export function Implants({ campaignId, sheet, language, readOnly }: ImplantsProps) {
  const { t } = useTranslation()
  const label = useScene(campaignId).data?.implant_label // the world's own name; null: the UI's word
  const set = useSetImplant(campaignId)
  const implants = sheet.player.implants ?? {}
  const implanted = new Set(Object.values(implants).flat())
  const nameOf = (id: string) => sheet.inventory.find((line) => line.thing.id === id)?.thing.name ?? id
  const candidates = sheet.inventory.filter((line) => line.thing.implant_slot && !implanted.has(line.thing.id))
  const slots = Object.entries(implants).filter(([, ids]) => ids.length > 0)
  if (slots.length === 0 && candidates.length === 0) return null
  const act = (itemId: string, install: boolean) => !set.isPending && set.mutate({ itemId, install })
  return (
    <Panel heading={label ? <span lang={language}>{label}</span> : t('character.implants.title')}>
      <div className="flex flex-col gap-3 font-ui">
        {set.isError && <RefusalError error={set.error} />}
        {slots.length === 0 && <p className="text-text-muted">{t('character.implants.none')}</p>}
        {slots.map(([slot, ids]) => (
          <section key={slot} className="flex flex-col gap-1">
            <h3 className="text-sm text-text-muted">
              {t('character.implants.slot', { slot, used: ids.length, capacity: sheet.implant_capacity ?? 1 })}
            </h3>
            <ul className="flex flex-col gap-1">
              {ids.map((id) => (
                <li key={id} className="flex min-h-11 items-center justify-between gap-2">
                  <span lang={language} className="font-semibold">
                    {nameOf(id)}
                  </span>
                  {!readOnly && (
                    <Button variant="ghost" aria-label={t('character.implants.removeOf', { name: nameOf(id) })} onClick={() => act(id, false)}>
                      {t('character.implants.remove')}
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          </section>
        ))}
        {!readOnly && candidates.length > 0 && (
          <ul className="flex flex-col gap-1 border-t border-border-subtle pt-2">
            {candidates.map(({ thing }) => (
              <li key={thing.id} className="flex min-h-11 items-center justify-between gap-2">
                <span lang={language}>{t('character.implants.carried', { name: thing.name, slot: thing.implant_slot })}</span>
                <Button variant="secondary" aria-label={t('character.implants.implantOf', { name: thing.name })} onClick={() => act(thing.id, true)}>
                  {t('character.implants.implant')}
                </Button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Panel>
  )
}
