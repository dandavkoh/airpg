import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { characterCheckOptions, type CharacterSpec, type WorldProfileEntry } from '../../api/queries/worldProfiles'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Field } from '../../design/primitives/Field'
import { fieldMessages } from '../../lib/fieldErrors'
import { StepForm } from './StepForm'
import type { StepProps } from './stepProps'

interface CharacterStepProps extends StepProps {
  profile: WorldProfileEntry
  onNext: () => void
  onBack: () => void
}

const toOptions = (values: readonly string[]) => values.map((value) => ({ value }))

/** Step 2: who the player is (FP-047). Next asks the backend to check the character first. */
export function CharacterStep({ draft, onChange, errors, onErrors, focusHeading, profile, onNext, onBack }: CharacterStepProps) {
  const { t } = useTranslation()
  const client = useQueryClient()
  const [checking, setChecking] = useState(false)
  const [failure, setFailure] = useState<unknown>(null)
  const set = (field: keyof Omit<CharacterSpec, 'attributes' | 'skills'>) => (value: string) =>
    onChange({ ...draft, character: { ...draft.character, [field]: value } })

  const next = async () => {
    setChecking(true)
    setFailure(null)
    try {
      await client.fetchQuery(characterCheckOptions(draft.profileId, draft.character))
      onErrors({})
      onNext()
    } catch (error) {
      const fields = fieldMessages(error, t, 'character.')
      if (Object.keys(fields).length > 0) onErrors(fields)
      else setFailure(error)
    } finally {
      setChecking(false)
    }
  }

  const lang = profile.profile.language // world data such as class names are in the profile's language
  return (
    <StepForm
      title={t('newGame.steps.character')}
      onSubmit={() => void next()}
      onBack={onBack}
      submitLabel={t('newGame.next')}
      busy={checking}
      focusHeading={focusHeading}
    >
      <div className="grid gap-4 md:grid-cols-2">
        <Field label={t('newGame.character.name')} value={draft.character.name} onChange={set('name')} error={errors['character.name']} />
        <Field label={t('newGame.character.gender')} value={draft.character.gender} onChange={set('gender')} error={errors['character.gender']} />
        <Field
          label={t('newGame.character.class')}
          value={draft.character.class_name}
          onChange={set('class_name')}
          suggestions={toOptions(profile.profile.available_classes)}
          error={errors['character.class_name']}
          lang={lang}
        />
        <Field
          label={t('newGame.character.race')}
          value={draft.character.race}
          onChange={set('race')}
          suggestions={toOptions(profile.profile.available_races)}
          error={errors['character.race']}
          lang={lang}
        />
      </div>
      <Field
        label={t('newGame.character.description')}
        value={draft.character.description}
        onChange={set('description')}
        error={errors['character.description']}
        multiline
      />
      {failure !== null && <ErrorState error={failure} onRetry={() => void next()} />}
    </StepForm>
  )
}
