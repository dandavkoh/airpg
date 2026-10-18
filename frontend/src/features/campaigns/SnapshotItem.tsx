import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useRestoreSnapshot, type SnapshotInfo } from '../../api/queries/campaigns'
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
    </li>
  )
}
