import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { characterCheckOptions, type WorldProfileEntry } from '../../api/queries/worldProfiles'
import { ErrorState } from '../../design/primitives/ErrorState'
import { languageName } from './languageName'
import { SaveProfileDialog } from './SaveProfileDialog'
import { StartDate } from './StartDate'
import { StepForm } from './StepForm'
import type { StepProps } from './stepProps'

interface SummaryStepProps extends StepProps {
  profile: WorldProfileEntry
  onStart: () => void
  onBack: () => void
  /** The last start was aborted by the player. */
  cancelled: boolean
  /** The last start failed without field errors (e.g. AI unavailable); the draft is kept. */
  failure: unknown
}

/** Step 4: everything at a glance, save it as a world profile (FP-048) or start the adventure. */
export function SummaryStep({ draft, onChange, focusHeading, profile, onStart, onBack, cancelled, failure }: SummaryStepProps) {
  const { t, i18n } = useTranslation()
  const check = useQuery(characterCheckOptions(draft.profileId, draft.character))
  const { character } = draft
  const raised = [...(check.data?.attributes ?? []), ...(check.data?.skills ?? [])]
    .filter((entry) => entry.value !== ('default' in entry ? entry.default : 1))
    .map((entry) => `${entry.label} ${entry.value}`)
    .join(', ')
  const who = [character.class_name, character.race, character.gender].filter(Boolean).join(' · ')
  return (
    <StepForm
      title={t('newGame.steps.summary')}
      onSubmit={onStart}
      onBack={onBack}
      submitLabel={t('newGame.start')}
      focusHeading={focusHeading}
      extra={<SaveProfileDialog base={profile} draft={draft} onSaved={(profileId) => onChange({ ...draft, profileId })} />}
    >
      {cancelled && (
        <p role="status" className="rounded-md border border-status-info p-3 font-ui text-status-info">
          {t('newGame.cancelled')}
        </p>
      )}
      {failure !== null && <ErrorState error={failure} />}
      <dl className="grid gap-x-6 gap-y-3 font-ui sm:grid-cols-[max-content_1fr]">
        <Entry term={t('newGame.summary.world')}>
          {profile.profile.name} <span className="text-text-muted">(<StartDate entry={profile} />)</span>
        </Entry>
        <Entry term={t('newGame.world.name')}>{draft.name}</Entry>
        <Entry term={t('newGame.world.language')}>{languageName(draft.language, i18n.language) ?? draft.language}</Entry>
        <Entry term={t('newGame.character.name')}>
          <span lang={profile.profile.language}>
            {character.name}
            {who && <span className="text-text-muted"> — {who}</span>}
          </span>
        </Entry>
        <Entry term={t('newGame.summary.points')}>{raised || t('newGame.summary.noPoints')}</Entry>
      </dl>
      <p className="font-ui text-sm text-text-muted">{t('newGame.summary.duration')}</p>
    </StepForm>
  )
}

function Entry({ term, children }: { term: string; children: ReactNode }) {
  return (
    <>
      <dt className="text-text-muted">{term}</dt>
      <dd className="font-semibold">{children}</dd>
    </>
  )
}
