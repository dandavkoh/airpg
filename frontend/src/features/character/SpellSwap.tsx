import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useSheet, useSwapSpell } from '../../api/queries/character'
import { Button } from '../../design/primitives/Button'
import { ErrorState } from '../../design/primitives/ErrorState'
import { RefusalError } from '../../design/primitives/RefusalError'
import { Skeleton } from '../../design/primitives/Skeleton'

interface SpellSwapProps {
  campaignId: string
  language: string | undefined
  /** Called once no spell waits any more. */
  onDone: () => void
}

/**
 * FP-182: a spell learned at the spell limit (with `forget_to_learn`) waits until the player forgets a known
 * spell for it or lets it go; turns wait meanwhile. Several waiting spells are answered one after another.
 */
export function SpellSwap({ campaignId, language, onDone }: SpellSwapProps) {
  const { t } = useTranslation()
  const sheet = useSheet(campaignId)
  const swap = useSwapSpell(campaignId)
  const [forget, setForget] = useState<string | null>(null)
  if (sheet.isError) return <ErrorState error={sheet.error} onRetry={() => void sheet.refetch()} />
  if (!sheet.data) return <Skeleton lines={3} />
  const { player } = sheet.data
  const waiting = player.pending_spells[0]
  if (!waiting) return <p>{t('spellSwap.none')}</p>
  const answer = (spellId: string | null) =>
    !swap.isPending &&
    swap.mutate(spellId, {
      onSuccess: (actor) => {
        setForget(null)
        if (actor.pending_spells.length === 0) onDone()
      },
    })
  return (
    <div className="flex flex-col gap-3">
      <p>{t('spellSwap.intro')}</p>
      <div className="rounded-md border border-accent-action p-3">
        <p lang={language} className="font-semibold">
          {waiting.name}
        </p>
        <p className="font-ui text-sm text-text-muted">{t(`character.spells.usage.${waiting.mana_usage}`)}</p>
        <p lang={language} className="text-sm">
          {waiting.effect_summary}
        </p>
      </div>
      <fieldset className="flex flex-col gap-2">
        <legend className="font-ui font-semibold">{t('spellSwap.forgetLegend')}</legend>
        {player.spells.map((spell) => (
          <label key={spell.id} className="flex min-h-11 items-center gap-2 font-ui">
            <input
              type="radio"
              name="forget-spell"
              className="size-5"
              checked={forget === spell.id}
              onChange={() => setForget(spell.id)}
            />
            <span lang={language}>{spell.name}</span>
          </label>
        ))}
      </fieldset>
      {swap.isError && <RefusalError error={swap.error} prefix="character.refused" />}
      <div className="flex flex-wrap gap-3">
        <Button aria-disabled={forget === null || swap.isPending} onClick={() => forget !== null && answer(forget)}>
          {t('spellSwap.learn', { name: waiting.name })}
        </Button>
        <Button variant="secondary" aria-disabled={swap.isPending} onClick={() => answer(null)}>
          {t('spellSwap.letGo', { name: waiting.name })}
        </Button>
      </div>
    </div>
  )
}
