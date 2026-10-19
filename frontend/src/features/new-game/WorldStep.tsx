import { useTranslation } from 'react-i18next'
import type { WorldProfileEntry } from '../../api/queries/worldProfiles'
import { Badge } from '../../design/primitives/Badge'
import { ThemePreview } from '../../design/theme/ThemePreview'
import { characterOf, LANGUAGE_SUGGESTIONS } from './draft'
import { Field } from '../../design/primitives/Field'
import { languageName } from './languageName'
import { StartDate } from './StartDate'
import { StepForm } from './StepForm'
import type { StepProps } from './stepProps'

interface WorldStepProps extends StepProps {
  profiles: readonly WorldProfileEntry[]
  profile: WorldProfileEntry
  onNext: () => void
}

/** Step 1: world profile (shipped or own, FP-048/NF-13) with its theme, campaign name and narration language (NF-12). */
export function WorldStep({ draft, onChange, errors, focusHeading, profiles, profile, onNext }: WorldStepProps) {
  const { t, i18n } = useTranslation()
  const suggestions = LANGUAGE_SUGGESTIONS.map((code) => ({ value: code, label: languageName(code, i18n.language) ?? code }))
  const language = languageName(draft.language, i18n.language)
  return (
    <StepForm title={t('newGame.steps.world')} onSubmit={onNext} submitLabel={t('newGame.next')} focusHeading={focusHeading}>
      <fieldset className="flex flex-col gap-3">
        <legend className="mb-2 font-ui font-semibold">{t('newGame.world.profile')}</legend>
        <div className="grid gap-3 md:grid-cols-2">
          {profiles.map((entry) => (
            <label
              key={entry.profile.id}
              className="flex cursor-pointer gap-3 rounded-lg border border-border-subtle bg-surface-raised p-4 has-checked:border-accent-action has-checked:shadow-raised"
            >
              <input
                type="radio"
                name="world-profile"
                value={entry.profile.id}
                checked={entry.profile.id === draft.profileId}
                onChange={() => onChange({ ...draft, profileId: entry.profile.id, character: characterOf(entry) })}
                className="mt-1 size-5 shrink-0 accent-accent-action"
              />
              <span className="flex flex-col gap-1">
                <span className="flex flex-wrap items-center gap-2">
                  <span className="font-display text-lg">{entry.profile.name}</span>
                  <Badge>{entry.builtin ? t('newGame.world.shipped') : t('newGame.world.own')}</Badge>
                </span>
                <span className="text-sm text-text-muted" lang={entry.profile.language}>
                  {entry.profile.description}
                </span>
              </span>
            </label>
          ))}
        </div>
      </fieldset>
      <div className="grid gap-6 md:grid-cols-2">
        <div className="flex flex-col gap-4">
          <p className="font-ui text-sm text-text-muted">
            <StartDate entry={profile} />
          </p>
          <Field
            label={t('newGame.world.name')}
            hint={t('newGame.world.nameHint')}
            value={draft.name}
            onChange={(name) => onChange({ ...draft, name })}
            error={errors.name}
          />
          <Field
            label={t('newGame.world.language')}
            hint={language ? t('newGame.world.languageHint', { name: language }) : t('newGame.world.languageFree')}
            value={draft.language}
            onChange={(value) => onChange({ ...draft, language: value.trim() })}
            suggestions={suggestions}
            error={errors.language}
          />
        </div>
        <ThemePreview themeId={profile.profile.ui_theme} />
      </div>
    </StepForm>
  )
}
