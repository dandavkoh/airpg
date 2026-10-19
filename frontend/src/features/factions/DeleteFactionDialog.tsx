import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useDeleteFaction, type Faction } from '../../api/queries/people'
import { Button } from '../../design/primitives/Button'
import { Dialog } from '../../design/primitives/Dialog'
import { ErrorState } from '../../design/primitives/ErrorState'
import { useToast } from '../../design/primitives/useToast'
import { refusalCode } from '../../lib/numbers'

/** Confirmation before a faction is removed; a faction still in use is refused (422) with the reason. */
export function DeleteFactionDialog({ campaignId, faction }: { campaignId: string; faction: Faction }) {
  const { t } = useTranslation()
  const toast = useToast()
  const remove = useDeleteFaction(campaignId)
  const [open, setOpen] = useState(false)
  const code = remove.error ? refusalCode(remove.error) : undefined
  const changeOpen = (next: boolean) => {
    if (!next) remove.reset()
    setOpen(next)
  }
  return (
    <Dialog
      open={open}
      onOpenChange={changeOpen}
      trigger={
        <Button variant="danger" aria-label={t('factions.deleteOf', { name: faction.name })}>
          {t('factions.delete')}
        </Button>
      }
      title={t('factions.deleteTitle', { name: faction.name })}
      description={t('factions.deleteDescription')}
      closeLabel={t('ui.cancel')}
      actions={
        <Button
          variant="danger"
          disabled={remove.isPending}
          onClick={() =>
            remove.mutate(faction.id, {
              onSuccess: () => {
                setOpen(false)
                toast({ message: t('factions.deleted', { name: faction.name }), tone: 'success' })
              },
            })
          }
        >
          {t('factions.deleteConfirm')}
        </Button>
      }
    >
      {remove.isError &&
        (code ? (
          <p role="alert" className="font-semibold text-status-danger">
            {t(`factions.deleteRefused.${code}`, { defaultValue: t('errors.invalid_action') })}
          </p>
        ) : (
          <ErrorState error={remove.error} />
        ))}
    </Dialog>
  )
}
