import { useId } from 'react'
import { useTranslation } from 'react-i18next'
import type { Faction } from '../../api/queries/worldProfiles'
import type { components } from '../../api/schema'
import { Field } from '../primitives/Field'
import { profileIdOf } from '../../lib/ids'
import { ID_MAX, LABEL_MAX, TEXT_MAX } from '../../lib/limits'
import { LinesField } from './LinesField'
import { ListEditor } from './ListEditor'
import { NumberField } from './NumberField'
import { SelectField } from './SelectField'

type Asset = components['schemas']['FactionAsset']
type Tier = components['schemas']['ReputationTier']
interface Relation {
  target: string
  status: string
  notes: string
}

export const newFaction = (): Faction => ({
  id: '',
  name: '',
  description: '',
  short_description: '',
  home_region: '',
  violence_level: 1,
  tags: [],
  goals: [],
  assets: [],
  relations: {},
  reputation_tiers: [],
  image_id: null,
})

// relations are a map by faction id in the backend; edited as a list of rows
const relationsOf = (faction: Faction): Relation[] =>
  Object.entries(faction.relations ?? {}).map(([target, r]) => ({ target, status: r.status, notes: r.notes ?? '' }))
const relationMap = (rows: readonly Relation[]): Faction['relations'] =>
  Object.fromEntries(rows.map(({ target, status, notes }) => [target, { status, notes }]))

export interface FactionFieldsProps {
  faction: Faction
  update: (faction: Faction) => void
  index: number
  others: readonly Faction[]
  /** Translated 422 messages by path inside the list, e.g. `0.name` (the index is `index`). */
  errors: Record<string, string>
  language: string
}

/**
 * FP-092: one faction with assets, relations and reputation tiers; used by the world profile editor
 * (FP-150) and the campaign's factions page (FP-144).
 */
export function FactionFields({ faction, update, index: i, others, errors, language }: FactionFieldsProps) {
  const { t } = useTranslation()
  const legendId = useId()
  const n = i + 1
  const err = (path: string) => errors[`${i}.${path}`]
  const rename = (name: string) =>
    // the id follows the name until it was changed by hand
    update({ ...faction, name, id: faction.id === profileIdOf(faction.name) ? profileIdOf(name) : faction.id })
  const text = (key: 'short_description' | 'description' | 'home_region', label: string, multiline = false) => (
    <Field
      label={label}
      value={faction[key] ?? ''}
      onChange={(value) => update({ ...faction, [key]: value })}
      error={err(key)}
      hint={t(`worldProfiles.factions.help.${key}`)}
      maxLength={key === 'home_region' ? LABEL_MAX : TEXT_MAX}
      multiline={multiline}
      lang={language}
    />
  )
  return (
    <fieldset aria-labelledby={legendId} className="flex flex-col gap-3">
      <legend id={legendId} className="font-ui text-lg font-semibold">
        {faction.name || t('worldProfiles.item.faction', { n })}
      </legend>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <Field label={t('worldProfiles.factions.name', { n })} value={faction.name} onChange={rename} error={err('name')} maxLength={LABEL_MAX} lang={language} />
        <Field
          label={t('worldProfiles.factions.id', { n })}
          value={faction.id}
          onChange={(id) => update({ ...faction, id })}
          error={err('id')}
          hint={t('worldProfiles.factions.help.id')}
          maxLength={ID_MAX}
        />
        {text('short_description', t('worldProfiles.factions.shortDescription'))}
        {text('home_region', t('worldProfiles.factions.homeRegion'))}
        <NumberField
          label={t('worldProfiles.factions.violence')}
          value={faction.violence_level ?? 1}
          onChange={(level) => update({ ...faction, violence_level: level ?? 0 })}
          error={err('violence_level')}
          hint={t('worldProfiles.factions.help.violence')}
        />
      </div>
      {text('description', t('worldProfiles.factions.description'), true)}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <LinesField
          label={t('worldProfiles.factions.tags')}
          value={faction.tags ?? []}
          onChange={(tags) => update({ ...faction, tags })}
          hint={t('worldProfiles.factions.help.tags')}
          lang={language}
        />
        <LinesField
          label={t('worldProfiles.factions.goals')}
          value={faction.goals ?? []}
          onChange={(goals) => update({ ...faction, goals })}
          hint={t('worldProfiles.factions.help.goals')}
          lang={language}
        />
      </div>
      <h4 className="font-ui font-semibold">{t('worldProfiles.factions.assets')}</h4>
      <p className="max-w-prose text-sm text-text-muted">{t('worldProfiles.factions.help.assets')}</p>
      <ListEditor<Asset>
        items={faction.assets ?? []}
        onChange={(assets) => update({ ...faction, assets })}
        create={() => ({ name: '', type: '', description: '' })}
        addLabel={t('worldProfiles.factions.addAsset')}
        itemLabel={(j) => t('worldProfiles.item.asset', { n: j + 1 })}
        renderItem={(asset, change, j) => (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <Field
              label={t('worldProfiles.factions.assetName', { n: j + 1 })}
              value={asset.name}
              onChange={(name) => change({ ...asset, name })}
              error={err(`assets.${j}.name`)}
              lang={language}
            />
            <Field label={t('worldProfiles.factions.assetType', { n: j + 1 })} value={asset.type ?? ''} onChange={(type) => change({ ...asset, type })} lang={language} />
            <Field
              label={t('worldProfiles.factions.assetDescription', { n: j + 1 })}
              value={asset.description ?? ''}
              onChange={(description) => change({ ...asset, description })}
              lang={language}
            />
          </div>
        )}
      />
      <h4 className="font-ui font-semibold">{t('worldProfiles.factions.relations')}</h4>
      <p className="max-w-prose text-sm text-text-muted">{t('worldProfiles.factions.help.relations')}</p>
      <ListEditor<Relation>
        items={relationsOf(faction)}
        onChange={(rows) => update({ ...faction, relations: relationMap(rows) })}
        create={() => ({ target: others.find((o) => !(o.id in (faction.relations ?? {})))?.id ?? '', status: '', notes: '' })}
        addLabel={t('worldProfiles.factions.addRelation')}
        itemLabel={(j) => t('worldProfiles.item.relation', { n: j + 1 })}
        renderItem={(relation, change, j) => (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <SelectField
              label={t('worldProfiles.factions.relationFaction', { n: j + 1 })}
              value={relation.target}
              onChange={(target) => change({ ...relation, target })}
              options={[
                { value: '', label: t('worldProfiles.factions.relationNone') },
                ...others.map((other) => ({ value: other.id, label: other.name || other.id })),
              ]}
              error={err(`relations.${relation.target}`)}
              lang={language}
            />
            <Field
              label={t('worldProfiles.factions.relationStatus', { n: j + 1 })}
              value={relation.status}
              onChange={(status) => change({ ...relation, status })}
              error={err(`relations.${relation.target}.status`)}
              placeholder={t('worldProfiles.factions.example.relationStatus')}
              maxLength={LABEL_MAX}
              lang={language}
            />
            <Field label={t('worldProfiles.factions.relationNotes', { n: j + 1 })} value={relation.notes} onChange={(notes) => change({ ...relation, notes })} lang={language} />
          </div>
        )}
      />
      <h4 className="font-ui font-semibold">{t('worldProfiles.factions.tiers')}</h4>
      <p className="max-w-prose text-sm text-text-muted">{t('worldProfiles.factions.help.tiers')}</p>
      <ListEditor<Tier>
        items={faction.reputation_tiers ?? []}
        onChange={(reputation_tiers) => update({ ...faction, reputation_tiers })}
        create={() => ({ threshold: 0, label: '', perks: [], penalties: [] })}
        addLabel={t('worldProfiles.factions.addTier')}
        itemLabel={(j) => t('worldProfiles.item.tier', { n: j + 1 })}
        renderItem={(tier, change, j) => (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Field
              label={t('worldProfiles.factions.tierLabel', { n: j + 1 })}
              value={tier.label}
              onChange={(label) => change({ ...tier, label })}
              error={err(`reputation_tiers.${j}.label`)}
              placeholder={t('worldProfiles.factions.example.tierLabel')}
              maxLength={LABEL_MAX}
              lang={language}
            />
            <NumberField
              label={t('worldProfiles.factions.tierThreshold', { n: j + 1 })}
              value={tier.threshold}
              onChange={(threshold) => change({ ...tier, threshold: threshold ?? 0 })}
              error={err(`reputation_tiers.${j}.threshold`)}
              hint={t('worldProfiles.factions.help.threshold')}
            />
            <LinesField label={t('worldProfiles.factions.tierPerks', { n: j + 1 })} value={tier.perks ?? []} onChange={(perks) => change({ ...tier, perks })} lang={language} />
            <LinesField
              label={t('worldProfiles.factions.tierPenalties', { n: j + 1 })}
              value={tier.penalties ?? []}
              onChange={(penalties) => change({ ...tier, penalties })}
              lang={language}
            />
          </div>
        )}
      />
    </fieldset>
  )
}
