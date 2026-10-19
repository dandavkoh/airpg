import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useAddExit, type NewExit } from '../../api/queries/map'
import { NumberField } from '../../design/forms/NumberField'
import { SelectField } from '../../design/forms/SelectField'
import { Button } from '../../design/primitives/Button'
import { Dialog } from '../../design/primitives/Dialog'
import { Field } from '../../design/primitives/Field'
import { RefusalError } from '../../design/primitives/RefusalError'
import { useToast } from '../../design/primitives/useToast'
import { fieldMessages } from '../../lib/fieldErrors'

const TARGETS = ['known', 'location', 'region'] as const
type Target = (typeof TARGETS)[number]
const DEFAULT_MINUTES = 5

interface WayDialogProps {
  campaignId: string
  from: { id: string; name: string }
  /** Places a way may lead to (the region's other places). */
  places: readonly { id: string; name: string }[]
  language: string
  /** Opened from the graph (context menu, shift-drag) instead of its own button; `to` is preselected. */
  control?: { to?: string; onClose: () => void }
}

/**
 * FP-063 (legacy "add exit"): a way from a place to a known one, or to a new place that is generated
 * when first entered: a room or spot in this region, or a region within it (the inn in the village).
 */
export function WayDialog({ campaignId, from, places, language, control }: WayDialogProps) {
  const { t } = useTranslation()
  const toast = useToast()
  const add = useAddExit(campaignId)
  const choice = useId()
  const [ownOpen, setOwnOpen] = useState(false)
  const open = control ? true : ownOpen
  const setOpen = (next: boolean) => (control ? !next && control.onClose() : setOwnOpen(next))
  const [target, setTarget] = useState<Target>(places.length > 0 ? 'known' : 'location')
  const [to, setTo] = useState(control?.to ?? places[0]?.id ?? '')
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [minutes, setMinutes] = useState(DEFAULT_MINUTES)
  const [twoWay, setTwoWay] = useState(true)
  const errors = fieldMessages(add.error, t)
  const changeOpen = (next: boolean) => {
    if (!next) add.reset()
    setOpen(next)
  }
  const submit = () => {
    const where: Partial<NewExit> =
      target === 'known' ? { to_location_id: to } : { new_place: { name, description, kind: target } }
    add.mutate(
      { from_location_id: from.id, travel_minutes: minutes, bidirectional: twoWay, ...where },
      {
        onSuccess: () => {
          setOpen(false)
          setName('')
          setDescription('')
          toast({ message: t('map.edit.wayAdded', { name: from.name }), tone: 'success' })
        },
      },
    )
  }
  return (
    <Dialog
      open={open}
      onOpenChange={changeOpen}
      trigger={
        !control && (
          <Button variant="ghost" aria-label={t('map.edit.addWayFrom', { name: from.name })}>
            {t('map.edit.addWay')}
          </Button>
        )
      }
      title={t('map.edit.wayTitle', { name: from.name })}
      closeLabel={t('ui.cancel')}
      actions={
        <Button disabled={add.isPending || (target !== 'known' && !name.trim()) || (target === 'known' && !to)} onClick={submit}>
          {t('map.edit.addWay')}
        </Button>
      }
    >
      <div className="flex flex-col gap-4 font-ui">
        <fieldset className="flex flex-col gap-1">
          <legend className="mb-1 font-semibold">{t('map.edit.leadsTo')}</legend>
          {TARGETS.map((option) => (
            <label key={option} className="flex min-h-11 items-center gap-2">
              <input
                type="radio"
                className="size-5"
                name={choice}
                checked={target === option}
                disabled={option === 'known' && places.length === 0}
                onChange={() => setTarget(option)}
              />
              {t(`map.edit.targets.${option}`)}
            </label>
          ))}
        </fieldset>
        {target === 'known' ? (
          <SelectField
            label={t('map.edit.destination')}
            value={to}
            onChange={setTo}
            options={places.map((place) => ({ value: place.id, label: place.name }))}
            lang={language}
            error={errors.to_location_id}
          />
        ) : (
          <>
            <Field label={t('map.edit.name')} value={name} onChange={setName} lang={language} error={errors['new_place.name']} />
            <Field
              label={t('map.edit.shortDescription')}
              hint={t('map.edit.newHint')}
              value={description}
              onChange={setDescription}
              lang={language}
              multiline
              error={errors['new_place.description']}
            />
          </>
        )}
        <NumberField label={t('map.edit.minutes')} value={minutes} onChange={(value) => setMinutes(value ?? 0)} error={errors.travel_minutes} />
        <label className="flex min-h-11 items-center gap-2">
          <input type="checkbox" className="size-5" checked={twoWay} onChange={(event) => setTwoWay(event.target.checked)} />
          {t('map.edit.twoWay')}
        </label>
        {add.isError && Object.keys(errors).length === 0 && <RefusalError error={add.error} prefix="map.refused" />}
      </div>
    </Dialog>
  )
}
