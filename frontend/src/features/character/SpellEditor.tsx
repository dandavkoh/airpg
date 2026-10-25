import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useAddSpell, useEditSpell, type CharacterSheet } from '../../api/queries/character'
import { SelectField } from '../../design/forms/SelectField'
import { Button } from '../../design/primitives/Button'
import { Dialog } from '../../design/primitives/Dialog'
import { Field } from '../../design/primitives/Field'
import { RefusalError } from '../../design/primitives/RefusalError'
import { fieldMessages } from '../../lib/fieldErrors'

type Spell = CharacterSheet['spells'][number]['spell']

const USAGES = ['low', 'medium', 'high'] as const

const EMPTY: Spell = { id: '', name: '', description: '', effect_summary: '', mana_usage: 'low' }

/**
 * FP-182: rewrite one learned spell — name, effect, description, mana usage — or, without `spell`, add a new
 * one. The backend keeps the id, checks that the name stays unique and the limit holds, and works out the
 * cost; spells have no level, they grow with the character.
 */
export function SpellEditor({ campaignId, spell, language }: { campaignId: string; spell?: Spell; language: string }) {
  const { t } = useTranslation()
  const update = useEditSpell(campaignId)
  const create = useAddSpell(campaignId)
  const edit = spell ? update : create
  const initial = spell ?? EMPTY
  const [open, setOpen] = useState(false)
  const [draft, setDraft] = useState(initial)
  const errors = fieldMessages(edit.error, t)
  const text = { name: draft.name, description: draft.description, effect_summary: draft.effect_summary, mana_usage: draft.mana_usage }
  const save = () => {
    if (edit.isPending) return
    const done = { onSuccess: () => setOpen(false) }
    if (spell) update.mutate({ spellId: spell.id, text }, done)
    else create.mutate(text, done)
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
        spell ? (
          <Button variant="ghost" aria-label={t('character.spells.editOf', { name: spell.name })}>
            {t('character.spells.edit')}
          </Button>
        ) : (
          <Button variant="secondary">{t('character.spells.add')}</Button>
        )
      }
      title={spell ? t('character.spells.editTitle', { name: spell.name }) : t('character.spells.add')}
      description={t('character.spells.grows')}
      closeLabel={t('ui.cancel')}
      actions={
        <Button aria-disabled={edit.isPending} onClick={save}>
          {t('character.spells.save')}
        </Button>
      }
    >
      <div className="flex flex-col gap-3">
        {edit.isError && Object.keys(errors).length === 0 && <RefusalError error={edit.error} prefix="character.spells.editRefused" />}
        <Field
          label={t('character.spells.field.name')}
          value={draft.name}
          onChange={(name) => setDraft({ ...draft, name })}
          error={errors.name}
          lang={language}
          maxLength={200}
        />
        <SelectField
          label={t('character.spells.field.usage')}
          value={draft.mana_usage}
          onChange={(usage) => setDraft({ ...draft, mana_usage: USAGES.find((u) => u === usage) ?? draft.mana_usage })}
          options={USAGES.map((usage) => ({ value: usage, label: t(`character.spells.usage.${usage}`) }))}
        />
        <Field
          label={t('character.spells.field.effect')}
          value={draft.effect_summary}
          onChange={(effect_summary) => setDraft({ ...draft, effect_summary })}
          error={errors.effect_summary}
          lang={language}
        />
        <Field
          label={t('character.spells.field.description')}
          value={draft.description}
          onChange={(description) => setDraft({ ...draft, description })}
          error={errors.description}
          multiline
          lang={language}
        />
      </div>
    </Dialog>
  )
}
