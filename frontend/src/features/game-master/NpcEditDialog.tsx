import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useActor, useEditNpc, type ActorPatch } from '../../api/queries/gameMaster'
import { useFactions, type Actor } from '../../api/queries/people'
import { LinesField } from '../../design/forms/LinesField'
import { NumberField } from '../../design/forms/NumberField'
import { SelectField } from '../../design/forms/SelectField'
import { Button } from '../../design/primitives/Button'
import { Dialog } from '../../design/primitives/Dialog'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Field } from '../../design/primitives/Field'
import { Skeleton } from '../../design/primitives/Skeleton'
import { useToast } from '../../design/primitives/useToast'
import { fieldMessages } from '../../lib/fieldErrors'

interface NpcEditDialogProps {
  campaignId: string
  actorId: string
  language: string
  /** Names of other characters, for the relationship fields. */
  nameOf: (id: string) => string
  onClose: () => void
}

/** FP-050 (legacy NPC modal): edit an NPC in game master mode; only changed fields go to the backend. */
export function NpcEditDialog({ campaignId, actorId, language, nameOf, onClose }: NpcEditDialogProps) {
  const { t } = useTranslation()
  const actor = useActor(campaignId, actorId)
  return (
    <Dialog wide open onOpenChange={(open) => !open && onClose()} title={t('gm.npc.title', { name: actor.data?.name ?? '' })}>
      {actor.isPending && <Skeleton lines={6} />}
      {actor.isError && <ErrorState error={actor.error} onRetry={() => void actor.refetch()} />}
      {actor.data && <NpcForm campaignId={campaignId} actor={actor.data} language={language} nameOf={nameOf} onDone={onClose} />}
    </Dialog>
  )
}

const TEXTS = ['name', 'short_description', 'description', 'race', 'class_name', 'gender'] as const
const FLAGS = ['is_hostile', 'hidden_from_player', 'important', 'willing_to_trade'] as const

interface NpcFormProps {
  campaignId: string
  actor: Actor
  language: string
  nameOf: (id: string) => string
  onDone: () => void
}

function NpcForm({ campaignId, actor, language, nameOf, onDone }: NpcFormProps) {
  const { t } = useTranslation()
  const toast = useToast()
  const edit = useEditNpc(campaignId)
  const factions = useFactions(campaignId).data ?? []
  const [patch, setPatch] = useState<ActorPatch>({})
  const errors = fieldMessages(edit.error, t)
  const value = <K extends keyof ActorPatch>(key: K) => (key in patch ? patch[key] : (actor as unknown as ActorPatch)[key])
  const set = (changes: ActorPatch) => setPatch((current) => ({ ...current, ...changes }))
  const personality = actor.personality ?? { goals: [] }
  const needs = (value('need_bars') ?? {}) as Record<string, number>
  const relationships = (value('relationships') ?? {}) as Record<string, string>
  const save = () => {
    if (edit.isPending || Object.keys(patch).length === 0) return
    edit.mutate(
      { actorId: actor.id, patch },
      {
        onSuccess: () => {
          toast({ message: t('gm.npc.saved', { name: patch.name ?? actor.name }), tone: 'success' })
          onDone()
        },
      },
    )
  }
  return (
    <form
      noValidate
      className="flex flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault()
        save()
      }}
    >
      <div className="grid gap-3 md:grid-cols-2">
        {TEXTS.map((key) => (
          <Field
            key={key}
            label={t(`gm.npc.fields.${key}`)}
            value={String(value(key) ?? '')}
            onChange={(text) => set({ [key]: text })}
            multiline={key === 'description'}
            lang={language}
            error={errors[key]}
          />
        ))}
        <NumberField label={t('gm.npc.fields.currency')} value={value('currency')} onChange={(n) => set({ currency: n ?? 0 })} error={errors.currency} />
        <SelectField
          label={t('gm.npc.fields.faction_id')}
          value={String(value('faction_id') ?? '')}
          onChange={(id) => set({ faction_id: id || null })}
          options={[{ value: '', label: t('gm.npc.noFaction') }, ...factions.map((f) => ({ value: f.id, label: f.name }))]}
          lang={language}
          error={errors.faction_id}
        />
      </div>
      <fieldset className="flex flex-wrap gap-x-6 font-ui">
        <legend className="mb-1 font-semibold">{t('gm.npc.flags')}</legend>
        {FLAGS.map((key) => (
          <label key={key} className="flex min-h-11 items-center gap-2">
            <input type="checkbox" className="size-5" checked={Boolean(value(key))} onChange={(event) => set({ [key]: event.target.checked })} />
            {t(`gm.npc.fields.${key}`)}
          </label>
        ))}
      </fieldset>
      <LinesField
        label={t('gm.npc.fields.goals')}
        value={(patch.personality ?? personality).goals ?? []}
        onChange={(goals) => set({ personality: { ...personality, ...patch.personality, goals } })}
        lang={language}
        error={errors['personality.goals']}
      />
      <LinesField
        label={t('gm.npc.fields.important_memories')}
        value={(value('important_memories') ?? []) as string[]}
        onChange={(memories) => set({ important_memories: memories })}
        lang={language}
        error={errors.important_memories}
      />
      {Object.keys(needs).length > 0 && (
        <fieldset className="grid gap-3 md:grid-cols-2">
          <legend className="mb-1 font-ui font-semibold">{t('gm.npc.needs')}</legend>
          {Object.entries(needs).map(([bar, level]) => (
            <NumberField key={bar} label={bar} value={level} onChange={(n) => set({ need_bars: { ...needs, [bar]: n ?? 0 } })} error={errors[`need_bars.${bar}`]} />
          ))}
        </fieldset>
      )}
      {Object.keys(relationships).length > 0 && (
        <fieldset className="flex flex-col gap-3">
          <legend className="mb-1 font-ui font-semibold">{t('gm.npc.relationships')}</legend>
          {Object.entries(relationships).map(([other, text]) => (
            <Field
              key={other}
              label={t('gm.npc.towards', { name: nameOf(other) })}
              value={text}
              onChange={(next) => set({ relationships: { ...relationships, [other]: next } })}
              lang={language}
              error={errors[`relationships.${other}`]}
            />
          ))}
        </fieldset>
      )}
      {edit.isError && Object.keys(errors).length === 0 && <ErrorState error={edit.error} />}
      <div>
        <Button type="submit" aria-disabled={edit.isPending || Object.keys(patch).length === 0}>
          {t('gm.npc.save')}
        </Button>
      </div>
    </form>
  )
}
