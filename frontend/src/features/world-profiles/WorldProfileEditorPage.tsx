import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams, useSearchParams } from 'react-router'
import { useWorldProfile, useWorldProfiles, type StartProfile, type WorldProfile } from '../../api/queries/worldProfiles'
import { buttonClass } from '../../design/primitives/Button'
import { EmptyState } from '../../design/primitives/EmptyState'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Skeleton } from '../../design/primitives/Skeleton'
import { ProfileForm } from './ProfileForm'

/**
 * Routes `/world-profiles/:profileId` (edit an own profile), `/world-profiles/new?from=<id>` (a copy of
 * any profile, FP-150) and `/world-profiles/new` (an empty profile; the calendar is taken from the first
 * profile, since a calendar needs months, weekdays and seasons). Shipped profiles are read-only (the
 * backend answers 409), so they are only copied.
 */
export function WorldProfileEditorPage() {
  const { t } = useTranslation()
  const { profileId } = useParams()
  const [params] = useSearchParams()
  const isNew = profileId === undefined
  const blank = isNew && !params.has('from')
  const profiles = useWorldProfiles()
  const sourceId = (isNew ? (params.get('from') ?? profiles.data?.[0]?.profile.id) : profileId) ?? ''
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
  if (blank && profiles.isPending) return <Skeleton lines={6} />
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
  const initial: StartProfile = blank
    ? { calendar: entry.calendar, start_time: entry.start_time, profile: blankProfile(entry.profile) }
    : isNew
      ? { ...entry, profile: { ...entry.profile, name: t('worldProfiles.copyName', { name: entry.profile.name }) } }
      : entry
  return <ProfileForm key={`${sourceId}:${String(isNew)}:${String(blank)}`} initial={initial} isNew={isNew} back={back} />
}

/** An empty world: the base's rule numbers and module vocabulary stay, everything about its world goes. */
function blankProfile(base: WorldProfile): WorldProfile {
  return {
    ...base,
    id: '',
    name: '',
    description: '',
    theme: '',
    ui_theme: null,
    genre: '',
    tone: '',
    difficulty: '',
    magic_level: '',
    tech_level: '',
    writing_style_notes: '',
    context_preamble: '',
    character_instructions: '',
    starting_location_instructions: '',
    starting_location_type: '',
    currency_name: '',
    currency_name_plural: '',
    currency_notes: '',
    available_classes: [],
    available_races: [],
    default_player_name: '',
    default_player_description: '',
    default_skills: [],
    default_factions: [],
    default_faction_count: 0,
    custom_slop_words: [],
    hiding_attribute: null,
    hiding_skill: null,
    perception_attribute: null,
    perception_skill: null,
    tonal_scale: {},
    image_prefix_character: '',
    image_prefix_item: '',
    image_prefix_location: '',
    image_prefix_scenery: '',
  }
}
