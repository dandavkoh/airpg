import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { SceneView } from '../../api/queries/adventure'
import { groupByType } from '../../design/game/abilityGroups'
import { AbilityType } from '../../design/game/AbilityType'
import { Button } from '../../design/primitives/Button'
import { Popover } from '../../design/primitives/Popover'

type Ability = SceneView['player']['abilities'][number]

interface AbilitiesPanelProps {
  abilities: readonly Ability[]
  language: string
  /** Puts `[Name]` into the action at the cursor. */
  onPick: (name: string) => void
}

const typing = (target: EventTarget | null) =>
  target instanceof Element && target.closest('input, textarea, select, [contenteditable="true"]') !== null

/**
 * FP-034 (legacy `playerAbilitiesModal`, test `player_abilities_modal_ui`): a modeless panel with the known
 * abilities as cards by type; a click names the ability in the action. "A" opens it, except while typing.
 */
export function AbilitiesPanel({ abilities, language, onPick }: AbilitiesPanelProps) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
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
      {abilities.length === 0 ? (
        <p className="font-ui text-sm text-text-muted">{t('character.noAbilities')}</p>
      ) : (
        <div className="flex max-h-80 flex-col gap-3 overflow-y-auto">
          {groupByType(abilities).map((group) => (
            <section key={group.type} className="flex flex-col gap-1">
              <h3 className="font-ui text-sm font-semibold">{t(`abilities.types.${group.type}`, { defaultValue: group.type || t('abilities.untyped') })}</h3>
              {group.abilities.map((ability) => (
                <button
                  key={`${ability.level}-${ability.name}`}
                  type="button"
                  onClick={() => {
                    onPick(ability.name)
                    setOpen(false)
                  }}
                  className="flex min-h-11 flex-col items-start rounded-md border border-border-subtle p-2 text-left font-ui hover:border-accent-action"
                >
                  <span lang={language} className="font-semibold">
                    {ability.name}
                  </span>
                  <AbilityType type={ability.type} level={ability.level} />
                  {(ability.short_description || ability.description) && (
                    <span lang={language} className="text-sm">
                      {ability.short_description || ability.description}
                    </span>
                  )}
                </button>
              ))}
            </section>
          ))}
        </div>
      )}
    </Popover>
  )
}
