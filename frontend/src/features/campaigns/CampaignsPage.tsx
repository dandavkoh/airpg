import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { useCampaigns } from '../../api/queries/campaigns'
import { buttonClass } from '../../design/primitives/Button'
import { EmptyState } from '../../design/primitives/EmptyState'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Skeleton } from '../../design/primitives/Skeleton'
import { CampaignCard } from './CampaignCard'

/** Campaign overview (NF-06): most recently played first, delete to the trash, way to the snapshots. */
export function CampaignsPage() {
  const { t } = useTranslation()
  return (
    <>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-3xl">{t('campaigns.title')}</h1>
        <Link to="/new" className={buttonClass()}>
          {t('campaigns.newGame')}
        </Link>
      </div>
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
    return (
      <EmptyState
        title={t('campaigns.emptyTitle')}
        description={t('campaigns.emptyDescription')}
        action={
          <Link to="/new" className={buttonClass('secondary')}>
            {t('campaigns.startFirst')}
          </Link>
        }
      />
    )
  return (
    <ul className="flex flex-col gap-4">
      {campaigns.data.map((campaign) => (
        <CampaignCard key={campaign.id} campaign={campaign} />
      ))}
    </ul>
  )
}
