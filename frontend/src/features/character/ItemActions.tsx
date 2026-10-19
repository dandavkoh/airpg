import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router'
import { useScene } from '../../api/queries/adventure'
import type { CharacterSheet } from '../../api/queries/character'
import { useMergeStacks, useMoveThing, useSplitStack } from '../../api/queries/items'
import { NumberField } from '../../design/forms/NumberField'
import { Button } from '../../design/primitives/Button'
import { RefusalError } from '../../design/primitives/RefusalError'
import { withItemDialog } from '../../lib/itemDialogs'

type Line = CharacterSheet['inventory'][number]

interface ItemActionsProps {
  campaignId: string
  sheet: CharacterSheet
  line: Line
  language: string
}

/**
 * FP-081 (legacy inventory actions): drop here, give to someone present, split off part of a stack, merge
 * stacks of the same name; containers open and salvageable things go to the item dialogs. The backend
 * checks every move (422 with a rule code).
 */
export function ItemActions({ campaignId, sheet, line, language }: ItemActionsProps) {
  const { t } = useTranslation()
  const [, setParams] = useSearchParams()
  const present = useScene(campaignId).data?.present ?? []
  const move = useMoveThing(campaignId)
  const split = useSplitStack(campaignId)
  const merge = useMergeStacks(campaignId)
  const giveId = useId()
  const [amount, setAmount] = useState(line.count)
  const [receiver, setReceiver] = useState('')
  const { thing } = line
  const count = Math.min(Math.max(amount, 1), line.count)
  const twins = sheet.inventory.filter((other) => other.thing.id !== thing.id && other.thing.name === thing.name && other.slots.length === 0)
  const here = sheet.player.location_id
  const busy = move.isPending || split.isPending || merge.isPending
  const error = move.error ?? split.error ?? merge.error
  const to = receiver || present[0]?.id || ''

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-end gap-2">
        {line.count > 1 && (
          <div className="w-28">
            <NumberField label={t('items.amount')} value={amount} onChange={(value) => setAmount(value ?? line.count)} />
          </div>
        )}
        {here && (
          <Button
            variant="ghost"
            aria-disabled={busy}
            onClick={() => !busy && move.mutate({ thingId: thing.id, target: { kind: 'location', id: here }, count })}
          >
            {t('items.drop')}
          </Button>
        )}
        {line.count > 1 && count < line.count && (
          <Button variant="ghost" aria-disabled={busy} onClick={() => !busy && split.mutate({ thingId: thing.id, count })}>
            {t('items.split')}
          </Button>
        )}
        {twins.length > 0 && (
          <Button
            variant="ghost"
            aria-disabled={busy}
            onClick={() => !busy && merge.mutate({ keepId: thing.id, mergeIds: twins.map((twin) => twin.thing.id) })}
          >
            {t('items.merge')}
          </Button>
        )}
        {thing.is_container && (
          <Button variant="ghost" onClick={() => setParams((current) => withItemDialog(current, { container: thing.id }))}>
            {t('adventure.scene.open')}
          </Button>
        )}
        {thing.is_salvageable && (
          <Button variant="ghost" onClick={() => setParams((current) => withItemDialog(current, { craft: 'salvage', target: thing.id }))}>
            {t('items.craft.modes.salvage')}
          </Button>
        )}
      </div>
      {present.length > 0 && (
        <div className="flex flex-wrap items-end gap-2">
          <div className="flex flex-col gap-1">
            <label htmlFor={giveId} className="text-sm font-semibold">
              {t('items.giveTo')}
            </label>
            <select
              id={giveId}
              value={to}
              lang={language}
              onChange={(event) => setReceiver(event.target.value)}
              className="min-h-11 rounded-md border border-border-strong bg-surface-raised px-2 font-ui"
            >
              {present.map((actor) => (
                <option key={actor.id} value={actor.id}>
                  {actor.name}
                </option>
              ))}
            </select>
          </div>
          <Button
            variant="ghost"
            aria-disabled={busy}
            onClick={() => !busy && to && move.mutate({ thingId: thing.id, target: { kind: 'actor', id: to }, count })}
          >
            {t('items.give')}
          </Button>
        </div>
      )}
      {error && <RefusalError error={error} name={thing.name} />}
    </div>
  )
}
