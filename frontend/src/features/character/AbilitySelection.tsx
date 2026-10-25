import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import {
  useAbilitySelection,
  useChooseAbilities,
  useGenerateAbilityOptions,
  useSheet,
  type Actor,
  type Selection,
} from '../../api/queries/character'
import { Button } from '../../design/primitives/Button'
import { ErrorState } from '../../design/primitives/ErrorState'
import { RefusalError } from '../../design/primitives/RefusalError'
import { Skeleton } from '../../design/primitives/Skeleton'
import { AbilityType } from '../../design/game/AbilityType'

interface AbilitySelectionProps {
  campaignId: string
  language: string | undefined
  /** Called once no level waits for a choice any more. */
  onDone: () => void
}

interface Draft {
  level: number
  selected: string[]
  declined: string[]
  /** At the limit: known abilities given up, one for each one selected. */
  forgotten: string[]
}

/**
 * FP-034 (legacy `playerAbilitySelectionModal`): options per level from the AI, then exactly `required`
 * of them; options can be declined explicitly (`declined`, never offered again). At the ability limit
 * (`forget`) up to `required` are picked, each for a known ability forgotten; none keeps them all. One
 * live region reports every step. The backend decides count and validity.
 */
export function AbilitySelection({ campaignId, language, onDone }: AbilitySelectionProps) {
  const { t } = useTranslation()
  const selection = useAbilitySelection(campaignId)
  const generate = useGenerateAbilityOptions(campaignId)
  // here, not per level: the choice of the last level unmounts the options before the answer arrives
  const choose = useChooseAbilities(campaignId)
  const known = useSheet(campaignId).data?.player.abilities ?? []
  const [draft, setDraft] = useState<Draft | null>(null)
  const [hint, setHint] = useState(false)
  const [learned, setLearned] = useState<number | null>(null)
  const pending = selection.data ?? null
  // a new level-up starts with an empty choice (adjusting state while rendering)
  if (pending?.options_ready && draft?.level !== pending.level) {
    setDraft({ level: pending.level, selected: [], declined: [], forgotten: [] })
    setHint(false)
    setLearned(null)
  }
  const current = pending?.options_ready && draft?.level === pending.level ? draft : null

  const toggle = (name: string) => {
    if (!current || current.declined.includes(name)) return
    setHint(false)
    const selected = current.selected.includes(name) ? current.selected.filter((n) => n !== name) : [...current.selected, name]
    setDraft({ ...current, selected })
  }
  const decline = (name: string) => {
    if (!current) return
    const declined = current.declined.includes(name) ? current.declined.filter((n) => n !== name) : [...current.declined, name]
    setDraft({ ...current, declined, selected: current.selected.filter((n) => n !== name) })
  }
  const forget = (name: string) => {
    if (!current) return
    const forgotten = current.forgotten.includes(name) ? current.forgotten.filter((n) => n !== name) : [...current.forgotten, name]
    setHint(false)
    setDraft({ ...current, forgotten })
  }
  const complete = (pick: Draft, rule: Selection) =>
    rule.forget
      ? pick.selected.length <= rule.required && pick.forgotten.length === pick.selected.length
      : pick.selected.length === rule.required
  const submit = () => {
    if (!pending || !current || choose.isPending) return
    if (!complete(current, pending)) {
      setHint(true)
      return
    }
    const level = pending.level
    choose.mutate(
      { level, selected: current.selected, declined: current.declined, forgotten: pending.forget ? current.forgotten : [] },
      {
        onSuccess: (next) => {
          setLearned(level)
          if (next === null) onDone()
        },
      },
    )
  }

  const parts: string[] = learned === null ? [] : [t('abilities.learned', { level: learned })]
  if (generate.isPending) parts.push(t('abilities.generating'))
  else if (choose.isPending) parts.push(t('abilities.saving'))
  else if (pending && current && pending.forget)
    parts.push(
      hint
        ? t('abilities.forgetHint', { required: pending.required })
        : t('abilities.swapCount', { count: current.selected.length, forgotten: current.forgotten.length }),
    )
  else if (pending && current)
    parts.push(hint ? t('abilities.exactly', { required: pending.required }) : t('abilities.count', { count: current.selected.length, required: pending.required }))
  const status = parts.join(' ')

  let body
  if (selection.isPending) body = <Skeleton lines={3} />
  else if (selection.isError) body = <ErrorState error={selection.error} onRetry={() => void selection.refetch()} />
  else if (pending === null) body = <p>{t('abilities.none')}</p>
  else if (!pending.options_ready)
    body = (
      <div className="flex flex-col items-start gap-3">
        <p>{pending.forget ? t('abilities.forgetIntro', { level: pending.level, required: pending.required }) : t('abilities.intro', { level: pending.level, required: pending.required })}</p>
        {generate.isError ? (
          <ErrorState error={generate.error} onRetry={() => generate.mutate()} />
        ) : (
          <Button onClick={() => !generate.isPending && generate.mutate()} aria-disabled={generate.isPending}>
            {t('abilities.generate')}
          </Button>
        )}
      </div>
    )
  else if (current)
    body = (
      <Options
        language={language}
        pending={pending}
        selected={current.selected}
        declined={current.declined}
        onToggle={toggle}
        onDecline={decline}
        onSubmit={submit}
        busy={choose.isPending}
        complete={complete(current, pending)}
        error={choose.isError ? choose.error : null}
      >
        {pending.forget && <Forget known={known} language={language} forgotten={current.forgotten} onToggle={forget} />}
      </Options>
    )

  return (
    <div className="flex flex-col gap-3">
      {body}
      <p role="status" className="min-h-6 text-sm">
        {status}
      </p>
    </div>
  )
}

interface OptionsProps {
  language: string | undefined
  pending: Selection
  selected: string[]
  declined: string[]
  onToggle: (name: string) => void
  onDecline: (name: string) => void
  onSubmit: () => void
  busy: boolean
  /** The pick satisfies the rule (exact count, or one forgotten for each one picked). */
  complete: boolean
  error: Error | null
  /** At the limit: the known abilities to forget. */
  children?: ReactNode
}

function Options({ language, pending, selected, declined, onToggle, onDecline, onSubmit, busy, complete, error, children }: OptionsProps) {
  const { t } = useTranslation()
  return (
    <div className="flex flex-col gap-3">
      <h3 className="text-lg">{t('abilities.level', { level: pending.level })}</h3>
      <p>
        {pending.forget
          ? t('abilities.chooseUpTo', { required: pending.required, options: pending.options.length })
          : t('abilities.choose', { required: pending.required, options: pending.options.length })}
      </p>
      <ul className="grid gap-2 sm:grid-cols-2">
        {pending.options.map((option) => {
          const on = selected.includes(option.name)
          const off = declined.includes(option.name)
          return (
            <li key={option.name} className="flex flex-col gap-1">
              <button
                type="button"
                aria-pressed={on}
                aria-disabled={off}
                onClick={() => onToggle(option.name)}
                className={`flex min-h-11 w-full flex-col items-start gap-1 rounded-md border p-3 text-left font-ui ${
                  on ? 'border-accent-action bg-surface-sunken' : 'border-border-subtle bg-surface-raised'
                } ${off ? 'opacity-70' : ''}`}
              >
                <span className="flex flex-wrap items-baseline gap-2">
                  <span lang={language} className={`font-semibold ${off ? 'line-through' : ''}`}>
                    {option.name}
                  </span>
                  <span aria-hidden="true">{on ? '☑' : off ? '⊘' : '☐'}</span>
                </span>
                <AbilityType type={option.type} />
                {off && <span className="text-sm font-semibold text-status-warning">{t('abilities.declined')}</span>}
                {option.short_description && (
                  <span lang={language} className="text-sm font-semibold">
                    {option.short_description}
                  </span>
                )}
                {option.description && (
                  <span lang={language} className="text-sm">
                    {option.description}
                  </span>
                )}
              </button>
              <Button variant="ghost" onClick={() => onDecline(option.name)} aria-label={off ? t('abilities.undeclineOf', { name: option.name }) : t('abilities.declineOf', { name: option.name })}>
                {off ? t('abilities.undecline') : t('abilities.decline')}
              </Button>
            </li>
          )
        })}
      </ul>
      {children}
      {error && <RefusalError error={error} prefix="abilities.refused" />}
      <div>
        <Button onClick={onSubmit} aria-disabled={!complete || busy}>
          {t('abilities.submit')}
        </Button>
      </div>
    </div>
  )
}

interface ForgetProps {
  known: Actor['abilities']
  language: string | undefined
  forgotten: string[]
  onToggle: (name: string) => void
}

/** At the ability limit: the known abilities, each one can be given up for a new one. */
function Forget({ known, language, forgotten, onToggle }: ForgetProps) {
  const { t } = useTranslation()
  return (
    <fieldset className="flex flex-col gap-2">
      <legend className="font-ui font-semibold">{t('abilities.forgetLegend')}</legend>
      <ul className="flex flex-wrap gap-2">
        {known.map((ability) => {
          const on = forgotten.includes(ability.name)
          return (
            <li key={ability.name}>
              <Button
                variant={on ? 'danger' : 'secondary'}
                aria-pressed={on}
                aria-label={t('abilities.forgetOf', { name: ability.name })}
                onClick={() => onToggle(ability.name)}
              >
                <span lang={language} className={on ? 'line-through' : ''}>
                  {ability.name}
                </span>
              </Button>
            </li>
          )
        })}
      </ul>
    </fieldset>
  )
}
