import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useEditAbility, type Actor } from '../../api/queries/character'
import { SelectField } from '../../design/forms/SelectField'
import { Button } from '../../design/primitives/Button'
import { Dialog } from '../../design/primitives/Dialog'
import { Field } from '../../design/primitives/Field'
import { RefusalError } from '../../design/primitives/RefusalError'
import { fieldMessages } from '../../lib/fieldErrors'

type Ability = Actor['abilities'][number]

const TYPES = ['Active', 'Passive', 'Triggered'] as const

/**
 * FP-034: rewrite one known ability — name, short text, description, type. Abilities have no level, they
 * grow with the character; the backend checks that the name stays unique.
 */
export function AbilityEditor({ campaignId, ability, language }: { campaignId: string; ability: Ability; language: string }) {
  const { t } = useTranslation()
  const edit = useEditAbility(campaignId)
  const [open, setOpen] = useState(false)
  const [draft, setDraft] = useState(ability)
  const errors = fieldMessages(edit.error, t)
  // an older free-text type stays choosable until it is changed
  const types: readonly string[] = TYPES.some((type) => type === ability.type) || !ability.type ? TYPES : [...TYPES, ability.type]
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (next) setDraft(ability)
        edit.reset()
        setOpen(next)
      }}
      trigger={
        <Button variant="ghost" className="self-start" aria-label={t('abilities.editOf', { name: ability.name })}>
          {t('abilities.edit')}
        </Button>
      }
      title={t('abilities.editTitle', { name: ability.name })}
      description={t('abilities.editHint')}
      closeLabel={t('ui.cancel')}
      actions={
        <Button
          aria-disabled={edit.isPending}
          onClick={() => !edit.isPending && edit.mutate({ name: ability.name, ability: draft }, { onSuccess: () => setOpen(false) })}
        >
          {t('abilities.save')}
        </Button>
      }
    >
      <div className="flex flex-col gap-3">
        {edit.isError && !errors['ability.name'] && <RefusalError error={edit.error} prefix="abilities.editRefused" />}
        <Field
          label={t('abilities.field.name')}
          value={draft.name}
          onChange={(name) => setDraft({ ...draft, name })}
          error={errors['ability.name']}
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
