import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams, useSearchParams } from 'react-router'
import { useWorldProfile, type StartProfile } from '../../api/queries/worldProfiles'
import { buttonClass } from '../../design/primitives/Button'
import { EmptyState } from '../../design/primitives/EmptyState'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Skeleton } from '../../design/primitives/Skeleton'
import { ProfileForm } from './ProfileForm'

/**
 * Routes `/world-profiles/:profileId` (edit an own profile) and `/world-profiles/new?from=<id>` (a copy of
 * any profile, FP-150). Shipped profiles are read-only (the backend answers 409), so they are only copied.
 */
export function WorldProfileEditorPage() {
  const { t } = useTranslation()
  const { profileId } = useParams()
  const [params] = useSearchParams()
  const isNew = profileId === undefined
  const sourceId = (isNew ? params.get('from') : profileId) ?? ''
  const source = useWorldProfile(sourceId, sourceId !== '')
  const back = (
    <Link to="/world-profiles" className={buttonClass('secondary')}>
      {t('worldProfiles.back')}
    </Link>
  )

  // every state keeps the page's heading (F8: one h1 per screen)
  const titled = (title: string, body: ReactNode) => (
    <div className="flex flex-col gap-6">
      <h1 className="text-3xl">{title}</h1>
      {body}
    </div>
  )
  if (sourceId === '') return titled(t('worldProfiles.newTitle'), <EmptyState title={t('worldProfiles.chooseSource')} action={back} />)
  if (source.isPending) return <Skeleton lines={6} />
  if (source.isError) return <ErrorState error={source.error} onRetry={() => void source.refetch()} />
  const entry = source.data
  if (!isNew && entry.builtin) {
    return titled(
      t('worldProfiles.editTitle', { name: entry.profile.name }),
      <EmptyState
        title={t('worldProfiles.readOnly', { name: entry.profile.name })}
        action={
          <Link to={`/world-profiles/new?from=${encodeURIComponent(entry.profile.id)}`} className={buttonClass()}>
            {t('worldProfiles.copy')}
          </Link>
        }
      />,
    )
  }
  const initial: StartProfile = isNew
    ? { ...entry, profile: { ...entry.profile, name: t('worldProfiles.copyName', { name: entry.profile.name }) } }
    : entry
  return <ProfileForm key={`${sourceId}:${String(isNew)}`} initial={initial} isNew={isNew} back={back} />
}
