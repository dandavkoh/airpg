import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { useDeleteCampaign, useRenameCampaign, type Campaign } from '../../api/queries/campaigns'
import { Button, buttonClass } from '../../design/primitives/Button'
import { Dialog } from '../../design/primitives/Dialog'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Field } from '../../design/primitives/Field'
import { useToast } from '../../design/primitives/useToast'
import { fieldMessages } from '../../lib/fieldErrors'
import { formatDateTime } from '../../lib/format'

export function CampaignCard({ campaign }: { campaign: Campaign }) {
  const { t, i18n } = useTranslation()
  const headingId = useId()
  return (
    <li>
      <article
        aria-labelledby={headingId}
        className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-border-subtle bg-surface-raised p-5 shadow-raised"
      >
        <div>
          <h2 id={headingId} className="text-xl">
            {campaign.name}
          </h2>
          <p className="font-ui text-sm text-text-muted">
            {t('campaigns.lastPlayed', { date: formatDateTime(campaign.updated_at, i18n.language) })}
            {' · '}
            {t('campaigns.turns', { count: campaign.last_turn ?? 0 })}
          </p>
        </div>
        <div className="flex flex-wrap gap-3">
          <Link
            to={`/campaigns/${encodeURIComponent(campaign.id)}`}
            aria-label={t('campaigns.playOf', { name: campaign.name })}
            className={buttonClass()}
          >
            {t('campaigns.play')}
          </Link>
          <Link
            to={`/campaigns/${encodeURIComponent(campaign.id)}/snapshots`}
            aria-label={t('campaigns.snapshotsOf', { name: campaign.name })}
            className={buttonClass('secondary')}
          >
            {t('campaigns.snapshots')}
          </Link>
          <RenameCampaignDialog campaign={campaign} />
          <DeleteCampaignDialog campaign={campaign} />
        </div>
      </article>
    </li>
  )
}

/** Confirmation before the campaign moves to the trash; a failure stays in the dialog with its request id. */
function DeleteCampaignDialog({ campaign }: { campaign: Campaign }) {
  const { t } = useTranslation()
  const toast = useToast()
  const remove = useDeleteCampaign()
  const [open, setOpen] = useState(false)
  const changeOpen = (next: boolean) => {
    if (!next) remove.reset()
    setOpen(next)
  }
  const confirm = () =>
    remove.mutate(campaign.id, {
      onSuccess: () => {
        setOpen(false)
        toast({ message: t('campaigns.deleted', { name: campaign.name }), tone: 'success' })
      },
    })
  return (
    <Dialog
      open={open}
      onOpenChange={changeOpen}
      trigger={
        <Button variant="danger" aria-label={t('campaigns.deleteOf', { name: campaign.name })}>
          {t('campaigns.delete')}
        </Button>
      }
      title={t('campaigns.deleteTitle', { name: campaign.name })}
      description={t('campaigns.deleteDescription')}
      closeLabel={t('ui.cancel')}
      actions={
        <Button variant="danger" onClick={confirm} disabled={remove.isPending}>
          {t('campaigns.deleteConfirm')}
        </Button>
      }
    >
      {remove.isError && <ErrorState error={remove.error} />}
    </Dialog>
  )
}

/** NF-06: a new name for the campaign; the backend checks it, its field error stays in the dialog. */
function RenameCampaignDialog({ campaign }: { campaign: Campaign }) {
  const { t } = useTranslation()
  const rename = useRenameCampaign()
  const [open, setOpen] = useState(false)
  const [name, setName] = useState(campaign.name)
  const changeOpen = (next: boolean) => {
    rename.reset()
    setName(campaign.name)
    setOpen(next)
  }
  const fields = fieldMessages(rename.error, t)
  const save = () => rename.mutate({ id: campaign.id, name }, { onSuccess: () => setOpen(false) })
  return (
    <Dialog
      open={open}
      onOpenChange={changeOpen}
      trigger={
        <Button variant="secondary" aria-label={t('campaigns.renameOf', { name: campaign.name })}>
          {t('campaigns.rename')}
        </Button>
      }
      title={t('campaigns.renameTitle', { name: campaign.name })}
      closeLabel={t('ui.cancel')}
      actions={
        <Button type="submit" form={`rename-${campaign.id}`} disabled={rename.isPending}>
          {t('campaigns.renameConfirm')}
        </Button>
      }
    >
      <form
        id={`rename-${campaign.id}`}
        onSubmit={(event) => {
          event.preventDefault()
          save()
        }}
      >
        <Field label={t('campaigns.name')} value={name} onChange={setName} error={fields.name} />
      </form>
      {rename.isError && Object.keys(fields).length === 0 && <ErrorState error={rename.error} />}
    </Dialog>
  )
}
