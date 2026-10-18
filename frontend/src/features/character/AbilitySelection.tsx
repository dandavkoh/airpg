import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import {
  useAbilitySelection,
  useChooseAbilities,
  useGenerateAbilityOptions,
  type Selection,
} from '../../api/queries/character'
import { Button } from '../../design/primitives/Button'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Skeleton } from '../../design/primitives/Skeleton'
import { refusalCode } from './numbers'

interface AbilitySelectionProps {
  campaignId: string
  language: string | undefined
  /** Called once no level waits for a choice any more. */
  onDone: () => void
}

/**
 * FP-034 (basis, S20): options per level from the AI, then exactly `required` of them. The backend
 * decides count and validity; the client only sends `{level, selected}`. Complete in S37.
 */
export function AbilitySelection({ campaignId, language, onDone }: AbilitySelectionProps) {
  const { t } = useTranslation()
  const selection = useAbilitySelection(campaignId)
  const generate = useGenerateAbilityOptions(campaignId)
  // here, not in `Choice`: the choice of the last level unmounts it before the answer arrives;
  // explicit declines come in S37 (the backend already remembers every option not chosen)
  const choose = useChooseAbilities(campaignId)
  const submit = (level: number, selected: string[]) =>
    !choose.isPending && choose.mutate({ level, selected, declined: [] }, { onSuccess: (next) => next === null && onDone() })

  if (selection.isPending) return <Skeleton lines={3} />
  if (selection.isError) return <ErrorState error={selection.error} onRetry={() => void selection.refetch()} />
  if (selection.data === null) return <p>{t('abilities.none')}</p>
  const pending = selection.data
  if (!pending.options_ready) {
    return (
      <div className="flex flex-col items-start gap-3">
        <p>{t('abilities.intro', { level: pending.level, required: pending.required })}</p>
        <p role="status" className="text-sm text-text-muted">
          {generate.isPending && t('abilities.generating')}
        </p>
        {generate.isError ? (
          <ErrorState error={generate.error} onRetry={() => generate.mutate()} />
        ) : (
          <Button onClick={() => !generate.isPending && generate.mutate()} aria-disabled={generate.isPending}>
            {t('abilities.generate')}
          </Button>
        )}
      </div>
    )
  }
  // a new level starts with its own preselection
  return (
    <Choice
      key={pending.level}
      language={language}
      pending={pending}
      onSubmit={(selected) => submit(pending.level, selected)}
      busy={choose.isPending}
      error={choose.isError ? choose.error : null}
    />
  )
}

interface ChoiceProps {
  language: string | undefined
  pending: Selection
  onSubmit: (selected: string[]) => void
  busy: boolean
  error: Error | null
}

function Choice({ language, pending, onSubmit, busy, error }: ChoiceProps) {
  const { t } = useTranslation()
  const [selected, setSelected] = useState<string[]>(pending.preselected)
  const [hint, setHint] = useState(false)
  const complete = selected.length === pending.required

  const toggle = (name: string) => {
    setHint(false)
    setSelected((current) => (current.includes(name) ? current.filter((n) => n !== name) : [...current, name]))
  }
  const submit = () => {
    if (complete) onSubmit(selected)
    else setHint(true)
  }
  return (
    <div className="flex flex-col gap-3">
      <h3 className="text-lg">{t('abilities.level', { level: pending.level })}</h3>
      <p>{t('abilities.choose', { required: pending.required, options: pending.options.length })}</p>
      <ul className="flex flex-col gap-2">
        {pending.options.map((option) => {
          const on = selected.includes(option.name)
          return (
            <li key={option.name}>
              <button
                type="button"
                aria-pressed={on}
                onClick={() => toggle(option.name)}
                className={`flex min-h-11 w-full flex-col items-start gap-1 rounded-md border p-3 text-left font-ui ${
                  on ? 'border-accent-action bg-surface-sunken' : 'border-border-subtle bg-surface-raised'
                }`}
              >
                <span className="flex flex-wrap items-baseline gap-2">
                  <span aria-hidden="true">{on ? '☑' : '☐'}</span>
                  <span lang={language} className="font-semibold">
                    {option.name}
                  </span>
                  <span className="text-sm text-text-muted">
                    {t('abilities.meta', { type: option.type || t('abilities.untyped'), level: option.level })}
                  </span>
                </span>
                {(option.short_description || option.description) && (
                  <span lang={language} className="text-sm">
                    {option.short_description || option.description}
                  </span>
                )}
              </button>
            </li>
          )
        })}
      </ul>
      <p role="status" className="text-sm">
        {hint
          ? t('abilities.exactly', { required: pending.required })
          : t('abilities.count', { count: selected.length, required: pending.required })}
      </p>
      {error && <ChoiceError error={error} />}
      <div>
        <Button onClick={submit} aria-disabled={!complete || busy}>
          {t('abilities.submit')}
        </Button>
      </div>
    </div>
  )
}

/** A refused choice (422) says why by its rule code; the selection stays as it was. */
function ChoiceError({ error }: { error: Error }) {
  const { t } = useTranslation()
  const code = refusalCode(error)
  if (!code) return <ErrorState error={error} />
  return (
    <p role="alert" className="font-semibold text-status-danger">
      {t(`abilities.refused.${code}`, { defaultValue: t('errors.invalid_action') })}
    </p>
  )
}
