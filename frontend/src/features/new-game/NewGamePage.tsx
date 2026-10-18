import { useTranslation } from 'react-i18next'
import { useWorldProfiles } from '../../api/queries/worldProfiles'
import { EmptyState } from '../../design/primitives/EmptyState'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Skeleton } from '../../design/primitives/Skeleton'
import { NewGameWizard } from './NewGameWizard'

/** New game (FP-149, FP-047): world → character → points → summary, then the generation with its progress. */
export function NewGamePage() {
  const { t } = useTranslation()
  const profiles = useWorldProfiles()
  const [first, ...rest] = profiles.data ?? []
  let content
  if (profiles.isPending) content = <Skeleton lines={6} />
  else if (profiles.isError) content = <ErrorState error={profiles.error} onRetry={() => void profiles.refetch()} />
  else if (first === undefined) content = <EmptyState title={t('newGame.noProfiles')} />
  else content = <NewGameWizard profiles={[first, ...rest]} />
  return (
    <>
      <h1 className="mb-6 text-3xl">{t('newGame.title')}</h1>
      {content}
    </>
  )
}
