import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useEditQuest, type Quest } from '../../api/queries/adventure'
import { LinesField } from '../../design/forms/LinesField'
import { ListEditor } from '../../design/forms/ListEditor'
import { NumberField } from '../../design/forms/NumberField'
import { Button } from '../../design/primitives/Button'
import { Dialog } from '../../design/primitives/Dialog'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Field } from '../../design/primitives/Field'
import { fieldMessages } from '../../lib/fieldErrors'
import { profileIdOf } from '../../lib/ids'

type Objective = Quest['objectives'][number]

/**
 * FP-143 (legacy `questEditModal`): name, texts, secret notes, objectives and rewards as a whole. The
 * secret notes are game-master knowledge, so the backend accepts this only in game master mode (403).
 */
export function QuestEditor({ campaignId, quest, language }: { campaignId: string; quest: Quest; language: string | undefined }) {
  const { t } = useTranslation()
  const edit = useEditQuest(campaignId)
  const [open, setOpen] = useState(false)
  const [draft, setDraft] = useState(quest)
  const errors = fieldMessages(edit.error, t)
  const rewards = draft.rewards
  // a new objective gets its id from its text; existing ones keep theirs
  const withIds = (objectives: Objective[]) => objectives.map((o) => (o.id ? o : { ...o, id: profileIdOf(o.description) }))
  return (
    <Dialog
      open={open}
      wide
      onOpenChange={(next) => {
        if (next) setDraft(quest)
        edit.reset()
        setOpen(next)
      }}
      trigger={
        <Button variant="secondary" aria-label={t('quests.editOf', { name: quest.name })}>
          {t('quests.edit')}
        </Button>
      }
      title={t('quests.editTitle', { name: quest.name })}
      description={t('quests.editHint')}
      closeLabel={t('ui.cancel')}
      actions={
        <Button
          aria-disabled={edit.isPending}
          onClick={() =>
            !edit.isPending && edit.mutate({ ...draft, objectives: withIds(draft.objectives) }, { onSuccess: () => setOpen(false) })
          }
        >
          {t('quests.save')}
        </Button>
      }
    >
      <div className="flex flex-col gap-3">
        {edit.isError && <ErrorState error={edit.error} />}
        <Field label={t('quests.field.name')} value={draft.name} onChange={(name) => setDraft({ ...draft, name })} error={errors.name} lang={language} />
        <Field
          label={t('quests.field.description')}
          value={draft.description ?? ''}
          onChange={(description) => setDraft({ ...draft, description })}
          multiline
          lang={language}
        />
        <Field
          label={t('quests.field.secret')}
          value={draft.secret_notes ?? ''}
          onChange={(secret_notes) => setDraft({ ...draft, secret_notes })}
          multiline
          lang={language}
        />
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1 font-ui font-semibold">{t('quests.objectives')}</legend>
          <ListEditor<Objective>
            items={draft.objectives}
            onChange={(objectives) => setDraft({ ...draft, objectives })}
            create={() => ({ id: '', description: '', optional: false, completed: false })}
            addLabel={t('quests.addObjective')}
            itemLabel={(i) => t('quests.objectiveN', { n: i + 1 })}
            renderItem={(objective, update, i) => (
              <div className="flex flex-col gap-2">
                <Field
                  label={t('quests.objectiveN', { n: i + 1 })}
                  value={objective.description}
                  onChange={(description) => update({ ...objective, description })}
                  error={errors[`objectives.${i}.description`]}
                  lang={language}
                />
                <div className="flex flex-wrap gap-4 font-ui">
                  <label className="flex min-h-11 items-center gap-2">
                    <input type="checkbox" className="size-5" checked={objective.optional ?? false} onChange={(e) => update({ ...objective, optional: e.target.checked })} />
                    {t('quests.optional')}
                  </label>
                  <label className="flex min-h-11 items-center gap-2">
                    <input type="checkbox" className="size-5" checked={objective.completed ?? false} onChange={(e) => update({ ...objective, completed: e.target.checked })} />
                    {t('quests.done')}
                  </label>
                </div>
              </div>
            )}
          />
        </fieldset>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <NumberField
            label={t('quests.field.currency')}
            value={rewards.currency ?? 0}
            onChange={(currency) => setDraft({ ...draft, rewards: { ...rewards, currency: currency ?? 0 } })}
            error={errors['rewards.currency']}
          />
          <NumberField
            label={t('quests.field.xp')}
            value={rewards.xp ?? 0}
            onChange={(xp) => setDraft({ ...draft, rewards: { ...rewards, xp: xp ?? 0 } })}
            error={errors['rewards.xp']}
          />
        </div>
        <LinesField
          label={t('quests.field.items')}
          value={rewards.items ?? []}
          onChange={(items) => setDraft({ ...draft, rewards: { ...rewards, items } })}
          lang={language}
        />
      </div>
    </Dialog>
  )
}
