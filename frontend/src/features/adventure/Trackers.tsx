import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useChangeTracker, type SceneView, type TrackerChange } from '../../api/queries/adventure'
import { Deadline } from '../../design/game/Deadline'
import { NumberField } from '../../design/forms/NumberField'
import { SelectField } from '../../design/forms/SelectField'
import { Button } from '../../design/primitives/Button'
import { Dialog } from '../../design/primitives/Dialog'
import { Field } from '../../design/primitives/Field'
import { Meter } from '../../design/primitives/Meter'
import { RefusalError } from '../../design/primitives/RefusalError'
import { fieldMessages } from '../../lib/fieldErrors'
import { whole } from '../../lib/numbers'

type Line = SceneView['trackers'][number]
const KINDS = ['countdown', 'progress', 'percentage', 'count', 'text'] as const
type Kind = (typeof KINDS)[number]
const UNITS = { minutes: 1, hours: 60, days: 1440 } as const
type Unit = keyof typeof UNITS

/** FP-053 (legacy chat sidebar "Trackers"): deadlines, progress and counts the story keeps; a quest's time limit is one. */
export function Trackers({ campaignId, trackers, language }: { campaignId: string; trackers: readonly Line[]; language: string }) {
  const { t } = useTranslation()
  const change = useChangeTracker(campaignId)
  return (
    <div className="flex flex-col gap-2">
      {trackers.length === 0 ? (
        <p className="text-sm text-text-muted">{t('trackers.none')}</p>
      ) : (
        <ul className="flex flex-col gap-3">
          {trackers.map((line) => (
            <TrackerItem
              key={line.tracker.id}
              line={line}
              language={language}
              onRemove={() => !change.isPending && change.mutate({ type: 'tracker', action: 'remove', tracker_id: line.tracker.id })}
            />
          ))}
        </ul>
      )}
      {change.isError && <RefusalError error={change.error} prefix="trackers.refused" />}
      <div>
        <NewTracker campaignId={campaignId} language={language} />
      </div>
    </div>
  )
}

function TrackerItem({ line, language, onRemove }: { line: Line; language: string; onRemove: () => void }) {
  const { t, i18n } = useTranslation()
  const { tracker } = line
  const value = tracker.value ?? 0
  return (
    <li className="flex flex-col gap-1">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span lang={language} className="font-semibold">
          {tracker.name}
        </span>
        <Button variant="ghost" aria-label={t('trackers.removeOf', { name: tracker.name })} onClick={onRemove}>
          {t('trackers.remove')}
        </Button>
      </div>
      {tracker.kind === 'countdown' && line.remaining_minutes != null && (
        <p>
          <Deadline remaining={line.remaining_minutes} />
        </p>
      )}
      {tracker.kind === 'progress' && (
        <Meter
          label={t('trackers.progress')}
          value={value}
          max={tracker.total ?? 1}
          valueText={t('character.ofMax', { value: whole(value, i18n.language), max: whole(tracker.total ?? 0, i18n.language) })}
          tone="action"
        />
      )}
      {tracker.kind === 'percentage' && (
        <Meter label={t('trackers.progress')} value={value} max={100} valueText={`${whole(value, i18n.language)} %`} tone="action" />
      )}
      {tracker.kind === 'count' && <p>{whole(value, i18n.language)}</p>}
      {tracker.kind === 'text' && <p lang={language}>{tracker.text}</p>}
      {tracker.description && (
        <p lang={language} className="text-sm text-text-muted">
          {tracker.description}
        </p>
      )}
    </li>
  )
}

function NewTracker({ campaignId, language }: { campaignId: string; language: string }) {
  const { t } = useTranslation()
  const add = useChangeTracker(campaignId)
  const [open, setOpen] = useState(false)
  const [name, setName] = useState('')
  const [kind, setKind] = useState<Kind>('countdown')
  const [amount, setAmount] = useState(3)
  const [unit, setUnit] = useState<Unit>('days')
  const [value, setValue] = useState(0)
  const [total, setTotal] = useState(10)
  const [text, setText] = useState('')
  const [description, setDescription] = useState('')
  const errors = fieldMessages(add.error, t)
  const changeOpen = (next: boolean) => {
    if (!next) add.reset()
    setOpen(next)
  }
  const values: Partial<TrackerChange> = {
    countdown: { minutes: Math.round(amount * UNITS[unit]) },
    progress: { value, total },
    percentage: { value },
    count: { value },
    text: { text },
  }[kind]
  const submit = () =>
    add.mutate(
      { type: 'tracker', action: 'add', name, kind, description, ...values },
      {
        onSuccess: () => {
          setOpen(false)
          setName('')
          setDescription('')
        },
      },
    )
  return (
    <Dialog
      open={open}
      onOpenChange={changeOpen}
      trigger={<Button variant="secondary">{t('trackers.add')}</Button>}
      title={t('trackers.addTitle')}
      description={t('trackers.addHint')}
      closeLabel={t('ui.cancel')}
      actions={
        <Button disabled={add.isPending || !name.trim()} onClick={submit}>
          {t('trackers.add')}
        </Button>
      }
    >
      <div className="flex flex-col gap-4 font-ui">
        <Field label={t('trackers.name')} value={name} onChange={setName} lang={language} error={errors.name} />
        <SelectField
          label={t('trackers.kind')}
          value={kind}
          onChange={(next) => setKind(next as Kind)}
          options={KINDS.map((option) => ({ value: option, label: t(`trackers.kinds.${option}`) }))}
        />
        {kind === 'countdown' && (
          <div className="grid grid-cols-2 gap-3">
            <NumberField label={t('trackers.timeLeft')} value={amount} onChange={(next) => setAmount(next ?? 0)} error={errors.minutes} />
            <SelectField
              label={t('trackers.unit')}
              value={unit}
              onChange={(next) => setUnit(next as Unit)}
              options={(Object.keys(UNITS) as Unit[]).map((option) => ({ value: option, label: t(`trackers.units.${option}`) }))}
            />
          </div>
        )}
        {kind !== 'countdown' && kind !== 'text' && (
          <NumberField label={t('trackers.value')} value={value} onChange={(next) => setValue(next ?? 0)} error={errors.value} />
        )}
        {kind === 'progress' && <NumberField label={t('trackers.total')} value={total} onChange={(next) => setTotal(next ?? 0)} error={errors.total} />}
        {kind === 'text' && <Field label={t('trackers.text')} value={text} onChange={setText} lang={language} error={errors.text} />}
        <Field label={t('trackers.description')} value={description} onChange={setDescription} lang={language} multiline error={errors.description} />
        {add.isError && Object.keys(errors).length === 0 && <RefusalError error={add.error} prefix="trackers.refused" />}
      </div>
    </Dialog>
  )
}
