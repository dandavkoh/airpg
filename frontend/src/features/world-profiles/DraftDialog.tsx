import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useDraftSection, type DraftSection, type WorldProfile } from '../../api/queries/worldProfiles'
import { Button } from '../../design/primitives/Button'
import { Dialog } from '../../design/primitives/Dialog'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Field } from '../../design/primitives/Field'
import { useToast } from '../../design/primitives/useToast'
import { TEXT_MAX } from '../../lib/limits'

const UNNAMED = '—'

interface DraftDialogProps {
  section: DraftSection
  profile: WorldProfile
  /** The whole profile as the AI returned it; only this section's fields differ. */
  onDraft: (profile: WorldProfile) => void
}

/** FP-150: fills one section of the profile form by AI, guided by a free-text wish. */
export function DraftDialog({ section, profile, onDraft }: DraftDialogProps) {
  const { t } = useTranslation()
  const toast = useToast()
  const draft = useDraftSection()
  const [open, setOpen] = useState(false)
  const [instructions, setInstructions] = useState('')
  const name = t(`worldProfiles.section.${section}`)
  // a new profile has neither id nor name yet; the backend needs both, the form keeps its own
  const sent = { ...profile, id: profile.id || 'draft', name: profile.name.trim() || UNNAMED }
  const generate = () =>
    draft.mutate(
      { section, profile: sent, instructions },
      {
        onSuccess: (next) => {
          onDraft({ ...next, id: profile.id, name: section === 'general' ? next.name : profile.name })
          setOpen(false)
          toast({ message: t('worldProfiles.draft.done', { section: name }), tone: 'success' })
        },
      },
    )
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (draft.isPending) return // the answer would land in a closed dialog
        if (!next) draft.reset()
        setOpen(next)
      }}
      trigger={<Button variant="secondary">{t('worldProfiles.draft.open')}</Button>}
      title={t('worldProfiles.draft.title', { section: name })}
      description={[t('worldProfiles.draft.description'), section === 'factions' && t('worldProfiles.draft.factionsNote')].filter(Boolean).join(' ')}
      closeLabel={t('ui.cancel')}
      actions={
        <Button aria-disabled={draft.isPending} onClick={() => !draft.isPending && generate()}>
          {draft.isPending ? t('worldProfiles.draft.generating') : t('worldProfiles.draft.generate')}
        </Button>
      }
    >
      <div className="flex flex-col gap-3">
        <Field
          label={t('worldProfiles.draft.instructions')}
          value={instructions}
          onChange={setInstructions}
          placeholder={t('worldProfiles.draft.placeholder')}
          maxLength={TEXT_MAX}
          multiline
        />
        {draft.isError && <ErrorState error={draft.error} />}
      </div>
    </Dialog>
  )
}
