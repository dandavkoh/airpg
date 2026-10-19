import { useTranslation } from 'react-i18next'
import type { Faction } from '../../api/queries/worldProfiles'
import { FactionFields, newFaction } from '../../design/forms/FactionFields'
import { ListEditor } from '../../design/forms/ListEditor'

interface FactionsEditorProps {
  factions: readonly Faction[]
  onChange: (factions: Faction[]) => void
  /** Translated 422 messages by path inside the list, e.g. `0.name`. */
  errors: Record<string, string>
  language: string
}

/** FP-150, FP-092: the factions a new campaign starts with, with assets, relations and reputation tiers. */
export function FactionsEditor({ factions, onChange, errors, language }: FactionsEditorProps) {
  const { t } = useTranslation()
  return (
    <ListEditor
      items={factions}
      onChange={onChange}
      create={newFaction}
      addLabel={t('worldProfiles.factions.add')}
      itemLabel={(i) => factions[i]?.name || t('worldProfiles.item.faction', { n: i + 1 })}
      renderItem={(faction, update, i) => (
        <FactionFields
          faction={faction}
          update={update}
          index={i}
          others={factions.filter((other) => other.id && other.id !== faction.id)}
          errors={errors}
          language={language}
        />
      )}
    />
  )
}

