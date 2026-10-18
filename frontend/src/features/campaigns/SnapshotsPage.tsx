import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'
import { useCampaign, useCreateSnapshot, useSnapshots } from '../../api/queries/campaigns'
import { Button } from '../../design/primitives/Button'
import { EmptyState } from '../../design/primitives/EmptyState'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Skeleton } from '../../design/primitives/Skeleton'
import { SnapshotItem } from './SnapshotItem'

/** Snapshots of one campaign (FP-101): save one by hand, restore any (reversible, `pre-restore`). */
export function SnapshotsPage() {
  const { t } = useTranslation()
  const campaignId = useParams().campaignId ?? ''
  const campaign = useCampaign(campaignId)
  return (
    <>
      <Link to="/" className="font-ui text-accent-action underline-offset-4 hover:underline">
        <span aria-hidden="true">← </span>
        {t('snapshots.back')}
      </Link>
      {campaign.isPending && <Skeleton lines={2} />}
      {campaign.isError && <ErrorState error={campaign.error} onRetry={() => void campaign.refetch()} />}
      {campaign.isSuccess && (
        <>
          <h1 className="mt-4 mb-2 text-3xl">{t('campaigns.snapshotsOf', { name: campaign.data.name })}</h1>
          <p className="mb-6 max-w-prose text-text-muted">{t('snapshots.intro')}</p>
          <CreateSnapshot campaignId={campaignId} />
          <SnapshotList campaignId={campaignId} />
        </>
      )}
    </>
  )
}

function CreateSnapshot({ campaignId }: { campaignId: string }) {
  const { t } = useTranslation()
  const create = useCreateSnapshot(campaignId)
  return (
    <div className="mb-6 flex flex-col items-start gap-3">
      <Button onClick={() => create.mutate()} disabled={create.isPending}>
        {t('snapshots.create')}
      </Button>
      {create.isError && <ErrorState error={create.error} />}
    </div>
  )
}

function SnapshotList({ campaignId }: { campaignId: string }) {
  const { t } = useTranslation()
  const snapshots = useSnapshots(campaignId)
  if (snapshots.isPending) return <Skeleton lines={3} />
  if (snapshots.isError) return <ErrorState error={snapshots.error} onRetry={() => void snapshots.refetch()} />
  if (snapshots.data.length === 0)
    return <EmptyState title={t('snapshots.emptyTitle')} description={t('snapshots.emptyDescription')} />
  const newestFirst = [...snapshots.data].sort((a, b) => b.seq - a.seq)
  return (
    <ul aria-label={t('snapshots.listLabel')} className="flex flex-col gap-3">
      {newestFirst.map((snapshot) => (
        <SnapshotItem key={snapshot.id} campaignId={campaignId} snapshot={snapshot} />
      ))}
    </ul>
  )
}
