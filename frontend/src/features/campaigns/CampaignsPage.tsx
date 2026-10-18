import { useTranslation } from 'react-i18next'
import { useCampaigns } from '../../api/queries/campaigns'
import { EmptyState } from '../../design/primitives/EmptyState'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Skeleton } from '../../design/primitives/Skeleton'
import { CampaignCard } from './CampaignCard'

/** Campaign overview (NF-06): most recently played first, delete to the trash, way to the snapshots. */
export function CampaignsPage() {
  const { t } = useTranslation()
  return (
    <>
      <h1 className="mb-6 text-3xl">{t('campaigns.title')}</h1>
      <CampaignList />
    </>
  )
}

function CampaignList() {
  const { t } = useTranslation()
  const campaigns = useCampaigns()
  if (campaigns.isPending) return <Skeleton lines={4} />
  if (campaigns.isError) return <ErrorState error={campaigns.error} onRetry={() => void campaigns.refetch()} />
  if (campaigns.data.length === 0)
    return <EmptyState title={t('campaigns.emptyTitle')} description={t('campaigns.emptyDescription')} />
  return (
    <ul className="flex flex-col gap-4">
      {campaigns.data.map((campaign) => (
        <CampaignCard key={campaign.id} campaign={campaign} />
      ))}
    </ul>
  )
}
