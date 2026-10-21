import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useDeleteSnapshot, useRestoreSnapshot, type SnapshotInfo } from '../../api/queries/campaigns'
import { Button } from '../../design/primitives/Button'
import { Dialog } from '../../design/primitives/Dialog'
import { ErrorState } from '../../design/primitives/ErrorState'
import { useToast } from '../../design/primitives/useToast'
import { formatDateTime } from '../../lib/format'

interface SnapshotItemProps {
  campaignId: string
  snapshot: SnapshotInfo
}

export function SnapshotItem({ campaignId, snapshot }: SnapshotItemProps) {
  const { t, i18n } = useTranslation()
  const toast = useToast()
  const restore = useRestoreSnapshot(campaignId)
  const [open, setOpen] = useState(false)
  const date = formatDateTime(snapshot.created_at, i18n.language)
  const changeOpen = (next: boolean) => {
    if (!next) restore.reset()
    setOpen(next)
  }
  const confirm = () =>
    restore.mutate(snapshot.id, {
      onSuccess: () => {
        setOpen(false)
        toast({ message: t('snapshots.restored', { turn: snapshot.turn }), tone: 'success' })
      },
    })
  return (
    <li className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-border-subtle bg-surface-raised px-4 py-3">
      <div>
        <p className="font-semibold">{t(`snapshots.reason.${snapshot.reason}`, { defaultValue: snapshot.reason })}</p>
        <p className="font-ui text-sm text-text-muted">{t('snapshots.entry', { turn: snapshot.turn, date })}</p>
      </div>
      <div className="flex flex-wrap gap-3">
        <Dialog
          open={open}
          onOpenChange={changeOpen}
          trigger={
            <Button variant="secondary" aria-label={t('snapshots.restoreOf', { turn: snapshot.turn, date })}>
              {t('snapshots.restore')}
            </Button>
          }
          title={t('snapshots.restoreTitle')}
          description={t('snapshots.restoreDescription', { turn: snapshot.turn, date })}
          closeLabel={t('ui.cancel')}
          actions={
            <Button onClick={confirm} disabled={restore.isPending}>
              {t('snapshots.restore')}
            </Button>
          }
        >
          {restore.isError && <ErrorState error={restore.error} />}
        </Dialog>
        <DeleteSnapshotDialog campaignId={campaignId} snapshot={snapshot} date={date} />
      </div>
    </li>
  )
}

/** Confirmation before the snapshot moves to the trash; nothing is deleted for good. */
function DeleteSnapshotDialog({ campaignId, snapshot, date }: SnapshotItemProps & { date: string }) {
  const { t } = useTranslation()
  const toast = useToast()
  const remove = useDeleteSnapshot(campaignId)
  const [open, setOpen] = useState(false)
  const changeOpen = (next: boolean) => {
    if (!next) remove.reset()
    setOpen(next)
  }
  const confirm = () =>
    remove.mutate(snapshot.id, {
      onSuccess: () => {
        setOpen(false)
        toast({ message: t('snapshots.deleted', { turn: snapshot.turn }), tone: 'success' })
      },
    })
  return (
    <Dialog
      open={open}
      onOpenChange={changeOpen}
      trigger={
        <Button variant="danger" aria-label={t('snapshots.deleteOf', { turn: snapshot.turn, date })}>
          {t('snapshots.delete')}
        </Button>
      }
      title={t('snapshots.deleteTitle')}
      description={t('snapshots.deleteDescription', { turn: snapshot.turn, date })}
      closeLabel={t('ui.cancel')}
      actions={
        <Button variant="danger" onClick={confirm} disabled={remove.isPending}>
          {t('snapshots.deleteConfirm')}
        </Button>
      }
    >
      {remove.isError && <ErrorState error={remove.error} />}
    </Dialog>
  )
}
