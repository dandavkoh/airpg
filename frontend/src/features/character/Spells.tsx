import { useId, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'
import { useRemoveSpell, type CharacterSheet } from '../../api/queries/character'
import { Button } from '../../design/primitives/Button'
import { Panel } from '../../design/primitives/Panel'
import { ACTION_PARAM } from '../../lib/actionDraft'
import { ConfirmAction } from './ConfirmAction'
import { LimitNote } from './LimitNote'
import { ResetButton } from './ResetButton'
import { SpellEditor } from './SpellEditor'

interface SpellsProps {
  campaignId: string
  sheet: CharacterSheet
  language: string
  readOnly: boolean
}

/**
 * FP-182: learned spells with level, mana cost and effect. Casting is an action: "Cast" drafts it in the
 * adventure view, the turn spends the mana. Cost and "enough mana" come from the backend, which checks
 * again when the turn runs.
 */
export function Spells({ campaignId, sheet, language, readOnly }: SpellsProps) {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const spells = sheet.spells ?? []
  const number = (value: number) => new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 1 }).format(value)
  const cast = (name: string) =>
    void navigate(`/campaigns/${encodeURIComponent(campaignId)}?${new URLSearchParams({ [ACTION_PARAM]: t('character.spells.castText', { name }) }).toString()}`)
  return (
    <Panel heading={t('character.spells.title')}>
      {!readOnly && <LimitNote campaignId={campaignId} kind="spells" count={spells.length} />}
      {spells.length === 0 ? (
        <p className="text-text-muted">{t('character.spells.none')}</p>
      ) : (
        <>
        <p className="mb-2 font-ui text-sm text-text-muted">{t('character.spells.grows')}</p>
        <ul className="grid gap-3 md:grid-cols-2">
          {spells.map(({ spell, cost, affordable }) => (
            <SpellItem
              key={spell.id}
              name={spell.name}
              meta={t('character.spells.meta', { cost: number(cost) })}
              effect={spell.effect_summary}
              language={language}
              action={
                readOnly ? null : (
                  <>
                    <Button
                      variant="secondary"
                      aria-label={t('character.spells.castOf', { name: spell.name })}
                      aria-disabled={!affordable}
                      onClick={() => affordable && cast(spell.name)}
                    >
                      {t('character.spells.cast')}
                    </Button>
                    {!affordable && <span className="text-sm text-status-warning">{t('character.spells.noMana')}</span>}
                    <SpellEditor campaignId={campaignId} spell={spell} language={language} />
                    <RemoveSpell campaignId={campaignId} spellId={spell.id} name={spell.name} />
                  </>
                )
              }
            />
          ))}
        </ul>
        </>
      )}
      {!readOnly && (
        <div className="mt-3 flex flex-wrap items-start gap-3">
          <SpellEditor campaignId={campaignId} language={language} />
          {spells.length > 0 && <ResetButton campaignId={campaignId} kind="spells" />}
        </div>
      )}
    </Panel>
  )
}

interface SpellItemProps {
  name: string
  meta: string
  effect: string
  language: string
  action: ReactNode
}

function SpellItem({ name, meta, effect, language, action }: SpellItemProps) {
  const id = useId()
  return (
    <li aria-labelledby={id} className="flex flex-col gap-1 rounded-md border border-border-subtle p-3">
      <span id={id} lang={language} className="font-semibold">
        {name}
      </span>
      <span className="font-ui text-sm text-text-muted">{meta}</span>
      <p lang={language} className="text-sm">
        {effect}
      </p>
      {action && <div className="flex flex-wrap items-center gap-2">{action}</div>}
    </li>
  )
}

function RemoveSpell({ campaignId, spellId, name }: { campaignId: string; spellId: string; name: string }) {
  const { t } = useTranslation()
  const remove = useRemoveSpell(campaignId)
  return (
    <ConfirmAction
      label={t('character.spells.forget')}
      ariaLabel={t('character.spells.forgetOf', { name })}
      title={t('character.spells.forgetTitle', { name })}
      description={t('character.spells.forgetDescription')}
      confirmLabel={t('character.spells.forget')}
      action={{ ...remove, mutate: (_, options) => remove.mutate(spellId, options) }}
    />
  )
}
