import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { characterCheckOptions, type CharacterCheck } from '../../api/queries/worldProfiles'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Meter } from '../../design/primitives/Meter'
import { Skeleton } from '../../design/primitives/Skeleton'
import { fieldMessages } from '../../lib/fieldErrors'
import { PointRow } from './PointRow'
import { StepForm } from './StepForm'
import type { StepProps } from './stepProps'

interface PointsStepProps extends StepProps {
  onNext: () => void
  onBack: () => void
}

type Kind = 'attributes' | 'skills'

/**
 * Step 3: spend attribute and skill points. Every change is checked by the backend first (bounds, free
 * points, BUG-07); only an accepted change enters the draft, a refused one shows its error at the row.
 */
export function PointsStep({ draft, onChange, errors, onErrors, focusHeading, onNext, onBack }: PointsStepProps) {
  const { t } = useTranslation()
  const client = useQueryClient()
  const check = useQuery(characterCheckOptions(draft.profileId, draft.character))
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState<unknown>(null)

  const set = async (kind: Kind, id: string, value: number) => {
    const character = { ...draft.character, [kind]: { ...draft.character[kind], [id]: value } }
    setBusy(true)
    setFailure(null)
    try {
      await client.fetchQuery(characterCheckOptions(draft.profileId, character))
      onErrors({})
      onChange({ ...draft, character })
    } catch (error) {
      const fields = fieldMessages(error, t, 'character.')
      if (Object.keys(fields).length > 0) onErrors(fields)
      else setFailure(error)
    } finally {
      setBusy(false)
    }
  }

  let body
  if (check.isPending) body = <Skeleton lines={8} />
  else if (check.isError) body = <ErrorState error={check.error} onRetry={() => void check.refetch()} />
  else body = <Pools check={check.data} busy={busy} errors={errors} onSet={(kind, id, value) => void set(kind, id, value)} />

  return (
    <StepForm
      title={t('newGame.steps.points')}
      onSubmit={onNext}
      onBack={onBack}
      submitLabel={t('newGame.next')}
      busy={busy || !check.isSuccess}
      focusHeading={focusHeading}
    >
      {body}
      {failure !== null && <ErrorState error={failure} />}
    </StepForm>
  )
}

interface PoolsProps {
  check: CharacterCheck
  busy: boolean
  errors: Record<string, string>
  onSet: (kind: Kind, id: string, value: number) => void
}

function Pools({ check, busy, errors, onSet }: PoolsProps) {
  const { t } = useTranslation()
  const { points } = check
  const pool = (remaining: number, total: number) => t('newGame.points.left', { count: remaining, total: Math.floor(total) })
  return (
    <div className="grid grid-cols-1 gap-8 lg:grid-cols-2">
      <section className="flex flex-col gap-3" aria-label={t('newGame.points.attributes')}>
        <div role="status">
          <Meter
            label={t('newGame.points.attributes')}
            value={points.attribute_remaining}
            max={Math.max(1, Math.floor(points.attribute_total))}
            valueText={pool(points.attribute_remaining, points.attribute_total)}
          />
        </div>
        <ul className="flex flex-col gap-2">
          {check.attributes.map((attribute) => (
            <PointRow
              key={attribute.id}
              label={attribute.label}
              abbreviation={attribute.abbreviation}
              description={attribute.description}
              value={attribute.value}
              min={check.min_attribute}
              max={points.max_attribute}
              busy={busy}
              error={errors[`character.attributes.${attribute.id}`]}
              onSet={(value) => onSet('attributes', attribute.id, value)}
            />
          ))}
        </ul>
      </section>
      <section className="flex flex-col gap-3" aria-label={t('newGame.points.skills')}>
        <div role="status">
          <Meter
            label={t('newGame.points.skills')}
            value={points.skill_remaining}
            max={Math.max(1, Math.floor(points.skill_total))}
            valueText={pool(points.skill_remaining, points.skill_total)}
            tone="info"
          />
        </div>
        <ul className="flex flex-col gap-2">
          {check.skills.map((skill) => (
            <PointRow
              key={skill.id}
              label={skill.label}
              description={skill.description}
              value={skill.value}
              min={check.min_skill}
              max={points.max_skill}
              busy={busy}
              error={errors[`character.skills.${skill.id}`]}
              onSet={(value) => onSet('skills', skill.id, value)}
            />
          ))}
        </ul>
      </section>
    </div>
  )
}
