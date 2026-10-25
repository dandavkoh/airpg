import { useId, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'
import {
  useCreateWorldProfile,
  useUpdateWorldProfile,
  type DraftSection,
  type StartProfile,
  type WorldProfile,
} from '../../api/queries/worldProfiles'
import { Button } from '../../design/primitives/Button'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Tabs } from '../../design/primitives/Tabs'
import { useToast } from '../../design/primitives/useToast'
import { fieldMessages } from '../../lib/fieldErrors'
import { profileIdOf } from '../../lib/ids'
import { CalendarTab } from './CalendarTab'
import { DraftDialog } from './DraftDialog'
import { FactionsEditor } from './FactionsEditor'
import { ModuleSlots } from './ModuleSlots'
import { ProfileFields } from './ProfileFields'
import { ThemeField } from './ThemeField'
import { TonalScale } from './TonalScale'
import { errorsUnder, FIELDS, SECTIONS, sectionOf, type Section } from './sections'

interface ProfileFormProps {
  initial: StartProfile
  isNew: boolean
  back: ReactNode
}

/**
 * The whole world profile in sections (FP-150, legacy `views/settings.njk`): every field goes to the backend
 * as is, which validates it; a 422 puts each message at its field and marks the section that holds it.
 */
export function ProfileForm({ initial, isNew, back }: ProfileFormProps) {
  const { t } = useTranslation()
  const toast = useToast()
  const navigate = useNavigate()
  const formId = useId()
  const [draft, setDraft] = useState(initial)
  const create = useCreateWorldProfile()
  const update = useUpdateWorldProfile()
  const save = isNew ? create : update
  const errors = fieldMessages(save.error, t)
  const flagged = new Set(Object.keys(errors).map(sectionOf))
  const profile = draft.profile
  const profileErrors = errorsUnder(errors, 'profile')
  const setProfile = (patch: Partial<WorldProfile>) => setDraft((old) => ({ ...old, profile: { ...old.profile, ...patch } }))

  const submit = () => {
    const body: StartProfile = isNew ? { ...draft, profile: { ...profile, id: profileIdOf(profile.name) } } : draft
    save.mutate(body, {
      onSuccess: (entry) => {
        toast({ message: t('worldProfiles.saved', { name: entry.profile.name }), tone: 'success' })
        if (isNew) void navigate(`/world-profiles/${encodeURIComponent(entry.profile.id)}`, { replace: true })
      },
    })
  }

  const drafting = (section: DraftSection) => (
    <div className="mb-4">
      <DraftDialog section={section} profile={profile} onDraft={setProfile} />
    </div>
  )

  const content: Record<Section, ReactNode> = {
    general: (
      <>
        {drafting('general')}
        <ProfileFields fields={FIELDS.general} profile={profile} onChange={setProfile} errors={profileErrors} />
        <ThemeField value={profile.ui_theme ?? ''} onChange={(ui_theme) => setProfile({ ui_theme: ui_theme || null })} error={profileErrors.ui_theme} />
      </>
    ),
    story: (
      <>
        {drafting('story')}
        <ProfileFields fields={FIELDS.story} profile={profile} onChange={setProfile} errors={profileErrors} />
        <TonalScale profile={profile} onChange={setProfile} errors={profileErrors} />
      </>
    ),
    player: (
      <>
        {drafting('player')}
        <ProfileFields fields={FIELDS.player} profile={profile} onChange={setProfile} errors={profileErrors} />
      </>
    ),
    factions: (
      <div className="flex flex-col gap-4">
        {drafting('factions')}
        <ProfileFields fields={FIELDS.factions} profile={profile} onChange={setProfile} errors={profileErrors} />
        <FactionsEditor
          factions={profile.default_factions ?? []}
          onChange={(default_factions) => setProfile({ default_factions })}
          errors={errorsUnder(profileErrors, 'default_factions')}
          language={profile.language ?? 'en'}
        />
      </div>
    ),
    calendar: <CalendarTab draft={draft} onChange={setDraft} errors={errors} />,
    rules: (
      <div className="flex flex-col gap-4">
        <ProfileFields fields={FIELDS.rules} profile={profile} onChange={setProfile} errors={profileErrors} />
        <ModuleSlots profile={profile} onChange={setProfile} errors={profileErrors} />
      </div>
    ),
    images: <ProfileFields fields={FIELDS.images} profile={profile} onChange={setProfile} errors={profileErrors} />,
  }

  return (
    <form
      id={formId}
      noValidate
      className="flex flex-col gap-6"
      onSubmit={(event) => {
        event.preventDefault()
        if (!save.isPending) submit()
      }}
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-3xl">{isNew ? t('worldProfiles.newTitle') : t('worldProfiles.editTitle', { name: initial.profile.name })}</h1>
        {back}
      </div>
      {save.isError && <ErrorState error={save.error} />}
      <Tabs
        label={t('worldProfiles.sections')}
        items={SECTIONS.map((section) => ({
          value: section,
          label: (
            <>
              {t(`worldProfiles.section.${section}`)}
              {flagged.has(section) && (
                <>
                  {' '}
                  <span aria-hidden="true" className="text-status-danger">
                    ⚠
                  </span>
                  <span className="sr-only">{t('worldProfiles.needsAttention')}</span>
                </>
              )}
            </>
          ),
          content: content[section],
        }))}
      />
      <div>
        <Button type="submit" aria-disabled={save.isPending}>
          {t('worldProfiles.save')}
        </Button>
      </div>
    </form>
  )
}
