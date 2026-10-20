import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { useDeleteWorldProfile, useWorldProfiles, type WorldProfileEntry } from '../../api/queries/worldProfiles'
import { Badge } from '../../design/primitives/Badge'
import { Button, buttonClass } from '../../design/primitives/Button'
import { Dialog } from '../../design/primitives/Dialog'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Skeleton } from '../../design/primitives/Skeleton'
import { useToast } from '../../design/primitives/useToast'

/** Route `/world-profiles` (FP-150): shipped profiles to copy, own ones to edit or move to the trash. */
export function WorldProfilesPage() {
  const { t } = useTranslation()
  const profiles = useWorldProfiles()
  return (
    <>
      <h1 className="mb-2 text-3xl">{t('worldProfiles.title')}</h1>
      <p className="mb-4 max-w-prose text-text-muted">{t('worldProfiles.intro')}</p>
      <p className="mb-6">
        <Link to="/world-profiles/new" className={buttonClass()}>
          {t('worldProfiles.new')}
        </Link>
      </p>
      {profiles.isPending && <Skeleton lines={4} />}
      {profiles.isError && <ErrorState error={profiles.error} onRetry={() => void profiles.refetch()} />}
      {profiles.isSuccess && (
        <ul className="flex flex-col gap-4">
          {profiles.data.map((entry) => (
            <ProfileCard key={entry.profile.id} entry={entry} />
          ))}
        </ul>
      )}
    </>
  )
}

function ProfileCard({ entry }: { entry: WorldProfileEntry }) {
  const { t } = useTranslation()
  const headingId = useId()
  const { profile } = entry
  const path = `/world-profiles/${encodeURIComponent(profile.id)}`
  return (
    <li>
      <article
        aria-labelledby={headingId}
        className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-border-subtle bg-surface-raised p-5 shadow-raised"
      >
        <div className="min-w-0">
          <h2 id={headingId} className="text-xl" lang={profile.language}>
            {profile.name}
          </h2>
          <p className="flex flex-wrap items-center gap-2 font-ui text-sm text-text-muted">
            <Badge>{entry.builtin ? t('worldProfiles.shipped') : t('worldProfiles.own')}</Badge>
            {profile.description && <span lang={profile.language}>{profile.description}</span>}
          </p>
        </div>
        <div className="flex flex-wrap gap-3">
          {!entry.builtin && (
            <Link to={path} aria-label={t('worldProfiles.editOf', { name: profile.name })} className={buttonClass()}>
              {t('worldProfiles.edit')}
            </Link>
          )}
          <Link
            to={`/world-profiles/new?from=${encodeURIComponent(profile.id)}`}
            aria-label={t('worldProfiles.copyOf', { name: profile.name })}
            className={buttonClass('secondary')}
          >
            {t('worldProfiles.copy')}
          </Link>
          {!entry.builtin && <DeleteProfileDialog entry={entry} />}
        </div>
      </article>
    </li>
  )
}

/** Confirmation before the profile moves to the trash; campaigns keep their own copy of it. */
function DeleteProfileDialog({ entry }: { entry: WorldProfileEntry }) {
  const { t } = useTranslation()
  const toast = useToast()
  const remove = useDeleteWorldProfile()
  const [open, setOpen] = useState(false)
  const { name, id } = entry.profile
  const changeOpen = (next: boolean) => {
    if (!next) remove.reset()
    setOpen(next)
  }
  const confirm = () =>
    remove.mutate(id, {
      onSuccess: () => {
        setOpen(false)
        toast({ message: t('worldProfiles.deleted', { name }), tone: 'success' })
      },
    })
  return (
    <Dialog
      open={open}
      onOpenChange={changeOpen}
      trigger={
        <Button variant="danger" aria-label={t('worldProfiles.deleteOf', { name })}>
          {t('worldProfiles.delete')}
        </Button>
      }
      title={t('worldProfiles.deleteTitle', { name })}
      description={t('worldProfiles.deleteDescription')}
      closeLabel={t('ui.cancel')}
      actions={
        <Button variant="danger" onClick={confirm} disabled={remove.isPending}>
          {t('worldProfiles.deleteConfirm')}
        </Button>
      }
    >
      {remove.isError && <ErrorState error={remove.error} />}
    </Dialog>
  )
}
