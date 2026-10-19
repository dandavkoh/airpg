import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useScene } from '../../api/queries/adventure'
import { useSheet } from '../../api/queries/character'
import { useCraft, type CraftOutcome } from '../../api/queries/items'
import type { components } from '../../api/schema'
import { SelectField } from '../../design/forms/SelectField'
import { RollCard, rollOfCheck } from '../../design/game/RollCard'
import { Button } from '../../design/primitives/Button'
import { Dialog } from '../../design/primitives/Dialog'
import { Field } from '../../design/primitives/Field'
import { CRAFT_MODES, type CraftMode } from '../../lib/itemDialogs'
import { minutes } from '../../lib/numbers'
import { RefusalError } from '../../design/primitives/RefusalError'

type Thing = components['schemas']['Thing']
type ThingKind = components['schemas']['ThingKind']

interface CraftingDialogProps {
  campaignId: string
  mode: CraftMode
  station: string | null
  target: string | null
  language: string
  onClose: () => void
}

/**
 * FP-083 (legacy `craftingModal`): craft, process, salvage or harvest. The player picks mode, station,
 * inputs and an intention; the backend judges plausibility, rolls and makes the result (two AI calls).
 */
export function CraftingDialog({ campaignId, mode: initialMode, station: initialStation, target: initialTarget, language, onClose }: CraftingDialogProps) {
  const { t, i18n } = useTranslation()
  const scene = useScene(campaignId)
  const sheet = useSheet(campaignId)
  const craft = useCraft(campaignId)
  const [mode, setMode] = useState<CraftMode>(initialMode)
  const [station, setStation] = useState(initialStation ?? '')
  const [target, setTarget] = useState(initialTarget ?? '')
  const [inputs, setInputs] = useState<string[]>([])
  const [name, setName] = useState('')
  const [kind, setKind] = useState<ThingKind>('item')
  const [notes, setNotes] = useState('')
  const [used, setUsed] = useState<string[]>([])

  // within reach: what the player carries (not worn) and what lies here
  const carried = sheet.data?.inventory.filter((line) => line.slots.length === 0) ?? []
  const here = scene.data?.things ?? []
  const reachable: { thing: Thing; count: number }[] = [...carried, ...here]
  const nameOf = (id: string) => reachable.find((s) => s.thing.id === id)?.thing.name ?? id
  const stations = here.filter(({ thing }) => thing.is_crafting_station || thing.is_processing_station || thing.id === initialStation)
  const needsTarget = mode === 'salvage' || mode === 'harvest'

  const submit = () => {
    if (craft.isPending) return
    setUsed(inputs.map(nameOf))
    craft.mutate({
      mode,
      station_id: needsTarget ? null : station || null,
      input_ids: inputs,
      target_id: needsTarget ? target || null : null,
      intended_name: name.trim() || null,
      intended_kind: kind,
      notes,
    })
  }

  return (
    <Dialog open wide onOpenChange={(next) => !next && onClose()} title={t('items.craft.title')} closeLabel={t('ui.close')}>
      <form
        noValidate
        className="flex flex-col gap-4 font-ui"
        onSubmit={(event) => {
          event.preventDefault()
          submit()
        }}
      >
        <ModeChoice mode={mode} onChange={setMode} />
        {needsTarget ? (
          <SelectField
            label={t('items.craft.target')}
            value={target}
            onChange={setTarget}
            options={[{ value: '', label: t('items.craft.choose') }, ...reachable.map(({ thing }) => ({ value: thing.id, label: thing.name }))]}
            lang={language}
          />
        ) : (
          <SelectField
            label={t('items.craft.station')}
            value={station}
            onChange={setStation}
            options={[{ value: '', label: t('items.craft.noStation') }, ...stations.map(({ thing }) => ({ value: thing.id, label: thing.name }))]}
            lang={language}
          />
        )}
        <fieldset className="flex flex-col gap-1">
          <legend className="mb-1 font-semibold">{t('items.craft.inputs')}</legend>
          {reachable.length === 0 && <p className="text-text-muted">{t('items.craft.noInputs')}</p>}
          {reachable.map(({ thing, count }) => (
            <label key={thing.id} className="flex min-h-11 items-center gap-2" lang={language}>
              <input
                type="checkbox"
                className="size-5"
                checked={inputs.includes(thing.id)}
                onChange={(event) =>
                  setInputs(event.target.checked ? [...inputs, thing.id] : inputs.filter((id) => id !== thing.id))
                }
              />
              {t('items.craft.input', { name: thing.name, count })}
            </label>
          ))}
        </fieldset>
        {!needsTarget && (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Field label={t('items.craft.intended')} value={name} onChange={setName} lang={language} />
            <SelectField
              label={t('items.craft.kind')}
              value={kind}
              onChange={(value) => setKind(value === 'scenery' ? 'scenery' : 'item')}
              options={[
                { value: 'item', label: t('items.craft.kindItem') },
                { value: 'scenery', label: t('items.craft.kindScenery') },
              ]}
            />
          </div>
        )}
        <Field label={t('items.craft.notes')} value={notes} onChange={setNotes} multiline lang={language} />
        {craft.isError && <RefusalError error={craft.error} />}
        <div>
          <Button type="submit" aria-disabled={craft.isPending}>
            {craft.isPending ? t('items.working') : t('items.craft.submit')}
          </Button>
        </div>
        {craft.data && (
          <Result outcome={craft.data} used={used} nameOf={nameOf} duration={minutes(craft.data.minutes, i18n.language)} language={language} />
        )}
      </form>
    </Dialog>
  )
}

function ModeChoice({ mode, onChange }: { mode: CraftMode; onChange: (mode: CraftMode) => void }) {
  const { t } = useTranslation()
  const name = useId()
  return (
    <fieldset className="flex flex-wrap gap-x-4 gap-y-1">
      <legend className="mb-1 font-semibold">{t('items.craft.mode')}</legend>
      {CRAFT_MODES.map((option) => (
        <label key={option} className="flex min-h-11 items-center gap-2">
          <input type="radio" className="size-5" name={name} checked={mode === option} onChange={() => onChange(option)} />
          {t(`items.craft.modes.${option}`)}
        </label>
      ))}
    </fieldset>
  )
}

interface ResultProps {
  outcome: CraftOutcome
  used: string[]
  nameOf: (id: string) => string
  duration: string
  language: string
}

function Result({ outcome, used, nameOf, duration, language }: ResultProps) {
  const { t } = useTranslation()
  const made = outcome.created_ids.map(nameOf)
  return (
    <section aria-label={t('items.craft.result')} className="flex flex-col gap-2 rounded-md border border-border-strong p-4">
      <h3 className="font-semibold">{t('items.craft.result')}</h3>
      {outcome.reason && <p lang={language}>{outcome.reason}</p>}
      {outcome.roll && <RollCard roll={rollOfCheck(outcome.roll)} />}
      {outcome.prose && (
        <p lang={language} className="font-narrative">
          {outcome.prose}
        </p>
      )}
      {outcome.plausible && <p className="text-sm text-text-muted">{t('items.craft.took', { duration })}</p>}
      {made.length > 0 && <p>{t('items.craft.made', { names: made.join(', ') })}</p>}
      {outcome.consumed_ids.length > 0 && used.length > 0 && <p className="text-sm text-text-muted">{t('items.craft.used', { names: used.join(', ') })}</p>}
    </section>
  )
}
