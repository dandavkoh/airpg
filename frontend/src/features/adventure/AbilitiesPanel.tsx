import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { SceneView } from '../../api/queries/adventure'
import { groupByType } from '../../design/game/abilityGroups'
import { AbilityType } from '../../design/game/AbilityType'
import { Button } from '../../design/primitives/Button'
import { Popover } from '../../design/primitives/Popover'

type Ability = SceneView['player']['abilities'][number]
type SpellLine = SceneView['spells'][number]

interface AbilitiesPanelProps {
  abilities: readonly Ability[]
  /** FP-182: learned spells with the backend's cost and whether the mana covers it now. */
  spells?: readonly SpellLine[]
  language: string
  /** Puts `[Name]` into the action at the cursor. */
  onPick: (name: string) => void
}

const typing = (target: EventTarget | null) =>
  target instanceof Element && target.closest('input, textarea, select, [contenteditable="true"]') !== null

/**
 * FP-034 (legacy `playerAbilitiesModal`, test `player_abilities_modal_ui`): a modeless panel with the known
 * abilities as cards by type, then the learned spells (FP-182) with their cost; a click names the ability or
 * spell in the action. A spell the mana does not cover cannot be picked. "A" opens it, except while typing.
 */
export function AbilitiesPanel({ abilities, spells = [], language, onPick }: AbilitiesPanelProps) {
  const { t, i18n } = useTranslation()
  const [open, setOpen] = useState(false)
  const pick = (name: string) => {
    onPick(name)
    setOpen(false)
  }
  const number = (value: number) => new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 1 }).format(value)
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key.toLowerCase() !== 'a' || event.ctrlKey || event.metaKey || event.altKey || typing(event.target)) return
      event.preventDefault()
      setOpen(true)
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [])
  return (
    <Popover
      open={open}
      onOpenChange={setOpen}
      label={t('adventure.abilities.title')}
      trigger={
        <Button variant="ghost" aria-keyshortcuts="a">
          {t('adventure.abilities.open')}
        </Button>
      }
    >
      <h2 className="mb-2 font-ui font-semibold">{t('adventure.abilities.title')}</h2>
      <div className="flex max-h-80 flex-col gap-3 overflow-y-auto">
        {abilities.length === 0 && <p className="font-ui text-sm text-text-muted">{t('character.noAbilities')}</p>}
        {groupByType(abilities).map((group) => (
            <section key={group.type} className="flex flex-col gap-1">
              <h3 className="font-ui text-sm font-semibold">{t(`abilities.types.${group.type}`, { defaultValue: group.type || t('abilities.untyped') })}</h3>
              {group.abilities.map((ability) => (
                <button
                  key={ability.name}
                  type="button"
                  onClick={() => pick(ability.name)}
                  className="flex min-h-11 flex-col items-start rounded-md border border-border-subtle p-2 text-left font-ui hover:border-accent-action"
                >
                  <span lang={language} className="font-semibold">
                    {ability.name}
                  </span>
                  <AbilityType type={ability.type} />
                  {(ability.short_description || ability.description) && (
                    <span lang={language} className="text-sm">
                      {ability.short_description || ability.description}
                    </span>
                  )}
                </button>
              ))}
            </section>
          ))}
        {spells.length > 0 && (
          <section className="flex flex-col gap-1">
            <h3 className="font-ui text-sm font-semibold">{t('character.spells.title')}</h3>
            {spells.map(({ spell, cost, affordable }) => (
              <button
                key={spell.id}
                type="button"
                aria-disabled={!affordable}
                onClick={() => affordable && pick(spell.name)}
                className={`flex min-h-11 flex-col items-start rounded-md border border-border-subtle p-2 text-left font-ui ${affordable ? 'hover:border-accent-action' : 'opacity-70'}`}
              >
                <span lang={language} className="font-semibold">
                  {spell.name}
                </span>
                <span className="text-sm text-text-muted">{t('character.spells.meta', { cost: number(cost) })}</span>
                {!affordable && <span className="text-sm font-semibold text-status-warning">{t('character.spells.noMana')}</span>}
                <span lang={language} className="text-sm">
                  {spell.effect_summary}
                </span>
              </button>
            ))}
          </section>
        )}
      </div>
    </Popover>
  )
}
