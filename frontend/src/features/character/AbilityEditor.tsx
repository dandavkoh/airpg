import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useAddAbility, useEditAbility, type Actor } from '../../api/queries/character'
import { SelectField } from '../../design/forms/SelectField'
import { Button } from '../../design/primitives/Button'
import { Dialog } from '../../design/primitives/Dialog'
import { Field } from '../../design/primitives/Field'
import { RefusalError } from '../../design/primitives/RefusalError'
import { fieldMessages } from '../../lib/fieldErrors'

type Ability = Actor['abilities'][number]

const TYPES = ['Active', 'Passive', 'Triggered'] as const

const EMPTY: Ability = { name: '', description: '', short_description: '', type: 'Active' }

/**
 * FP-034: rewrite one known ability — name, short text, description, type — or, without `ability`, add a
 * new one. Abilities have no level, they grow with the character; the backend checks that the name stays
 * unique and the limit holds.
 */
export function AbilityEditor({ campaignId, ability, language }: { campaignId: string; ability?: Ability; language: string }) {
  const { t } = useTranslation()
  const update = useEditAbility(campaignId)
  const create = useAddAbility(campaignId)
  const edit = ability ? update : create
  const initial = ability ?? EMPTY
  const [open, setOpen] = useState(false)
  const [draft, setDraft] = useState(initial)
  const errors = fieldMessages(edit.error, t)
  const nameError = errors['ability.name'] ?? errors.name
  // an older free-text type stays choosable until it is changed
  const types: readonly string[] = TYPES.some((type) => type === initial.type) || !initial.type ? TYPES : [...TYPES, initial.type]
  const save = () => {
    if (edit.isPending) return
    const done = { onSuccess: () => setOpen(false) }
    if (ability) update.mutate({ name: ability.name, ability: draft }, done)
    else create.mutate(draft, done)
  }
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (next) setDraft(initial)
        edit.reset()
        setOpen(next)
      }}
      trigger={
        ability ? (
          <Button variant="ghost" className="self-start" aria-label={t('abilities.editOf', { name: ability.name })}>
            {t('abilities.edit')}
          </Button>
        ) : (
          <Button variant="secondary" className="self-start">
            {t('abilities.add')}
          </Button>
        )
      }
      title={ability ? t('abilities.editTitle', { name: ability.name }) : t('abilities.add')}
      description={t('abilities.editHint')}
      closeLabel={t('ui.cancel')}
      actions={
        <Button aria-disabled={edit.isPending} onClick={save}>
          {t('abilities.save')}
        </Button>
      }
    >
      <div className="flex flex-col gap-3">
        {edit.isError && !nameError && <RefusalError error={edit.error} prefix="abilities.editRefused" />}
        <Field
          label={t('abilities.field.name')}
          value={draft.name}
          onChange={(name) => setDraft({ ...draft, name })}
          error={nameError}
          lang={language}
          maxLength={200}
        />
        <SelectField
          label={t('abilities.field.type')}
          value={draft.type}
          onChange={(type) => setDraft({ ...draft, type })}
          options={types.map((type) => ({ value: type, label: t(`abilities.types.${type}`, { defaultValue: type }) }))}
        />
        <Field
          label={t('abilities.field.short')}
          value={draft.short_description}
          onChange={(short_description) => setDraft({ ...draft, short_description })}
          lang={language}
        />
        <Field
          label={t('abilities.field.description')}
          value={draft.description}
          onChange={(description) => setDraft({ ...draft, description })}
          multiline
          lang={language}
        />
      </div>
    </Dialog>
  )
}
