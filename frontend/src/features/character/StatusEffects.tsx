import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useRemoveStatusEffect, useSaveStatusEffect, type Actor } from '../../api/queries/character'
import { NumberField } from '../../design/forms/NumberField'
import { Button } from '../../design/primitives/Button'
import { Dialog } from '../../design/primitives/Dialog'
import { Field } from '../../design/primitives/Field'
import { Panel } from '../../design/primitives/Panel'
import { RefusalError } from '../../design/primitives/RefusalError'
import { fieldMessages } from '../../lib/fieldErrors'
import { minutes } from '../../lib/numbers'
import { ConfirmAction } from './ConfirmAction'

type Effect = Actor['status_effects'][number]

interface StatusEffectsProps {
  /** The player's own sheet: effects can be added, edited and removed there. */
  campaignId?: string
  effects: Effect[]
  language: string
}

/** FP-038: the character's status effects with time left; on the player's sheet they can be managed. */
export function StatusEffects({ campaignId, effects, language }: StatusEffectsProps) {
  const { t, i18n } = useTranslation()
  return (
    <Panel heading={t('character.status.title')}>
      {effects.length === 0 ? (
        <p className="text-text-muted">{t('character.status.none')}</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {effects.map((effect) => (
            <li key={effect.id}>
              <span lang={language} className="font-semibold">
                {effect.name}
              </span>{' '}
              <span className="font-ui text-sm text-text-muted">
                {effect.remaining_minutes == null
                  ? t('character.status.lasting')
                  : t('character.status.remaining', { time: minutes(effect.remaining_minutes, i18n.language) })}
              </span>
              <p lang={language} className="text-sm">
                {effect.description}
              </p>
              {campaignId && (
                <div className="flex flex-wrap gap-2">
                  <StatusEditor campaignId={campaignId} effect={effect} language={language} />
                  <RemoveStatus campaignId={campaignId} effect={effect} />
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      {campaignId && (
        <div className="mt-3">
          <StatusEditor campaignId={campaignId} language={language} />
        </div>
      )}
    </Panel>
  )
}

function RemoveStatus({ campaignId, effect }: { campaignId: string; effect: Effect }) {
  const { t } = useTranslation()
  const remove = useRemoveStatusEffect(campaignId)
  return (
    <ConfirmAction
      label={t('character.status.remove')}
      ariaLabel={t('character.status.removeOf', { name: effect.name })}
      title={t('character.status.removeTitle', { name: effect.name })}
      description={t('character.status.removeDescription')}
      confirmLabel={t('character.status.remove')}
      action={{ ...remove, mutate: (_, options) => remove.mutate(effect.id, options) }}
    />
  )
}

const EMPTY = { name: '', description: '', remaining_minutes: null as number | null }

/** Without `effect` it adds a new one. Only name, description and time left are written; modifiers stay. */
function StatusEditor({ campaignId, effect, language }: { campaignId: string; effect?: Effect; language: string }) {
  const { t } = useTranslation()
  const save = useSaveStatusEffect(campaignId)
  const [open, setOpen] = useState(false)
  const initial = effect
    ? { name: effect.name, description: effect.description, remaining_minutes: effect.remaining_minutes ?? null }
    : EMPTY
  const [draft, setDraft] = useState(initial)
  const errors = fieldMessages(save.error, t)
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (next) setDraft(initial)
        save.reset()
        setOpen(next)
      }}
      trigger={
        effect ? (
          <Button variant="ghost" aria-label={t('character.status.editOf', { name: effect.name })}>
            {t('character.status.edit')}
          </Button>
        ) : (
          <Button variant="secondary">{t('character.status.add')}</Button>
        )
      }
      title={effect ? t('character.status.editTitle', { name: effect.name }) : t('character.status.add')}
      description={t('character.status.hint')}
      closeLabel={t('ui.cancel')}
      actions={
        <Button
          aria-disabled={save.isPending}
          onClick={() =>
            !save.isPending && save.mutate({ effectId: effect?.id, text: draft }, { onSuccess: () => setOpen(false) })
          }
        >
          {t('character.status.save')}
        </Button>
      }
    >
      <div className="flex flex-col gap-3">
        {save.isError && Object.keys(errors).length === 0 && <RefusalError error={save.error} prefix="character.refused" />}
        <Field
          label={t('character.status.field.name')}
          value={draft.name}
          onChange={(name) => setDraft({ ...draft, name })}
          error={errors.name}
          lang={language}
          maxLength={200}
        />
        <Field
          label={t('character.status.field.description')}
          value={draft.description}
          onChange={(description) => setDraft({ ...draft, description })}
          error={errors.description}
          multiline
          lang={language}
          maxLength={2000}
        />
        <NumberField
          label={t('character.status.field.minutes')}
          hint={t('character.status.field.minutesHint')}
          value={draft.remaining_minutes}
          onChange={(remaining_minutes) => setDraft({ ...draft, remaining_minutes })}
          error={errors.remaining_minutes}
          nullable
        />
      </div>
    </Dialog>
  )
}
