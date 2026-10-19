import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useSetStanding, type Faction } from '../../api/queries/people'
import { NumberField } from '../../design/forms/NumberField'
import { Button } from '../../design/primitives/Button'
import { ErrorState } from '../../design/primitives/ErrorState'
import { fieldMessages } from '../../lib/fieldErrors'

interface StandingFormProps {
  campaignId: string
  faction: Faction
  /** The player's standing as the backend has it. */
  value: number
}

/** FP-046 (legacy "Player Standing"): sets the standing; the backend checks the range (422). */
export function StandingForm({ campaignId, faction, value }: StandingFormProps) {
  const { t } = useTranslation()
  const set = useSetStanding(campaignId)
  const [draft, setDraft] = useState<number | null>(null)
  const error = fieldMessages(set.error, t).value
  return (
    <form
      noValidate
      className="flex flex-wrap items-end gap-3"
      onSubmit={(event) => {
        event.preventDefault()
        if (draft !== null && !set.isPending) set.mutate({ factionId: faction.id, value: draft }, { onSuccess: () => setDraft(null) })
      }}
    >
      <NumberField label={t('factions.standingWith', { name: faction.name })} value={draft ?? value} onChange={setDraft} error={error} />
      <Button type="submit" variant="secondary" aria-disabled={set.isPending}>
        {t('factions.setStanding')}
      </Button>
      {set.isError && !error && <ErrorState error={set.error} />}
    </form>
  )
}
