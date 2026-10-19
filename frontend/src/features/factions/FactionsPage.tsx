import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router'
import { useScene } from '../../api/queries/adventure'
import { useFactions, useSaveFaction, useStandings, type Faction, type Standing } from '../../api/queries/people'
import { FactionFields, newFaction } from '../../design/forms/FactionFields'
import { Picture } from '../../design/game/Picture'
import { Button } from '../../design/primitives/Button'
import { EmptyState } from '../../design/primitives/EmptyState'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Skeleton } from '../../design/primitives/Skeleton'
import { fieldMessages } from '../../lib/fieldErrors'
import { DeleteFactionDialog } from './DeleteFactionDialog'
import { StandingForm } from './StandingForm'

/**
 * Route `/campaigns/:campaignId/factions` (FP-144, legacy factions tab): every faction with the player's
 * standing and the tier the backend names (FP-046); factions are created, edited and deleted here.
 */
export function FactionsPage() {
  const { campaignId = '' } = useParams()
  const { t } = useTranslation()
  const factions = useFactions(campaignId)
  const standings = useStandings(campaignId)
  const language = useScene(campaignId).data?.language ?? 'en'
  const [creating, setCreating] = useState(false)
  const all = factions.data ?? []

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-3xl">{t('factions.title')}</h1>
        {!creating && (
          <Button variant="secondary" onClick={() => setCreating(true)}>
            {t('factions.new')}
          </Button>
        )}
      </div>
      {creating && (
        <FactionForm
          campaignId={campaignId}
          faction={newFaction()}
          index={0}
          others={all}
          isNew
          language={language}
          onDone={() => setCreating(false)}
        />
      )}
      {factions.isPending && <Skeleton lines={4} />}
      {factions.isError && <ErrorState error={factions.error} onRetry={() => void factions.refetch()} />}
      {factions.isSuccess &&
        (all.length === 0 ? (
          <EmptyState title={t('factions.empty')} />
        ) : (
          <ul className="flex flex-col gap-4">
            {all.map((faction, index) => (
              <FactionCard
                key={faction.id}
                campaignId={campaignId}
                faction={faction}
                index={index}
                others={all.filter((other) => other.id !== faction.id)}
                standing={standings.data?.find((s) => s.faction_id === faction.id)}
                language={language}
              />
            ))}
          </ul>
        ))}
    </div>
  )
}

interface FactionCardProps {
  campaignId: string
  faction: Faction
  index: number
  others: readonly Faction[]
  standing: Standing | undefined
  language: string
}

function FactionCard({ campaignId, faction, index, others, standing, language }: FactionCardProps) {
  const { t } = useTranslation()
  const headingId = useId()
  const formId = useId()
  const [editing, setEditing] = useState(false)
  return (
    <li>
      <article aria-labelledby={headingId} className="flex flex-col gap-3 rounded-lg border border-border-subtle bg-surface-raised p-5 shadow-raised">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex min-w-0 gap-3">
            <Picture kind="faction" id={faction.id} name={faction.name} imageId={faction.image_id} />
            <div className="min-w-0">
            <h2 id={headingId} lang={language} className="text-xl">
              {faction.name}
            </h2>
            {faction.short_description && (
              <p lang={language} className="text-sm">
                {faction.short_description}
              </p>
            )}
            {standing && (
              <p className="font-ui text-sm text-text-muted">
                {standing.tier
                  ? t('factions.standingTier', { value: standing.value, tier: standing.tier })
                  : t('factions.standing', { value: standing.value })}
              </p>
            )}
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button
              variant="secondary"
              aria-expanded={editing}
              aria-controls={formId}
              aria-label={t('factions.editOf', { name: faction.name })}
              onClick={() => setEditing(!editing)}
            >
              {t('factions.edit')}
            </Button>
            <DeleteFactionDialog campaignId={campaignId} faction={faction} />
          </div>
        </div>
        <StandingForm campaignId={campaignId} faction={faction} value={standing?.value ?? 0} />
        <div id={formId}>
          {editing && (
            <FactionForm
              campaignId={campaignId}
              faction={faction}
              index={index}
              others={others}
              isNew={false}
              language={language}
              onDone={() => setEditing(false)}
            />
          )}
        </div>
      </article>
    </li>
  )
}

interface FactionFormProps {
  campaignId: string
  faction: Faction
  index: number
  others: readonly Faction[]
  isNew: boolean
  language: string
  onDone: () => void
}

/** The faction as a whole goes to the backend (POST or PUT); a 422 stays in the form at its fields. */
function FactionForm({ campaignId, faction, index, others, isNew, language, onDone }: FactionFormProps) {
  const { t } = useTranslation()
  const save = useSaveFaction(campaignId)
  const [draft, setDraft] = useState(faction)
  const errors = fieldMessages(save.error, t, `${index}.`)
  return (
    <form
      noValidate
      className="flex flex-col gap-4 rounded-md border border-border-strong p-4"
      onSubmit={(event) => {
        event.preventDefault()
        if (!save.isPending) save.mutate({ faction: draft, isNew }, { onSuccess: onDone })
      }}
    >
      {save.isError && <ErrorState error={save.error} />}
      <FactionFields faction={draft} update={setDraft} index={index} others={others} errors={errors} language={language} />
      <div className="flex flex-wrap gap-3">
        <Button type="submit" aria-disabled={save.isPending}>
          {isNew ? t('factions.create') : t('factions.save')}
        </Button>
        <Button variant="ghost" onClick={onDone}>
          {t('ui.cancel')}
        </Button>
      </div>
    </form>
  )
}
