import { useTranslation } from 'react-i18next'
import type { WorldProfile } from '../../api/queries/worldProfiles'
import type { components } from '../../api/schema'
import { Field } from '../../design/primitives/Field'
import { ListEditor } from '../../design/forms/ListEditor'
import { ID_MAX, LABEL_MAX, TEXT_MAX } from '../../lib/limits'

type SlotType = components['schemas']['ModuleSlotType']

interface ModuleSlotsProps {
  profile: WorldProfile
  onChange: (patch: Partial<WorldProfile>) => void
  errors: Record<string, string>
}

/** FP-180: the socket vocabulary for item modules (legacy presets Module, Crystal, Mod, Materia). */
export function ModuleSlots({ profile, onChange, errors }: ModuleSlotsProps) {
  const { t } = useTranslation()
  const slots = profile.module_slot_types ?? []
  return (
    <fieldset className="flex flex-col gap-3">
      <legend className="mb-2 font-ui text-lg font-semibold">{t('worldProfiles.slots.title')}</legend>
      <p className="max-w-prose text-sm text-text-muted">{t('worldProfiles.slots.hint')}</p>
      {errors.module_slot_types && <p className="text-sm text-status-danger">{errors.module_slot_types}</p>}
      <ListEditor<SlotType>
        items={slots}
        onChange={(module_slot_types) => onChange({ module_slot_types })}
        create={() => ({ id: '', label: '', description: '' })}
        addLabel={t('worldProfiles.slots.add')}
        itemLabel={(i) => t('worldProfiles.item.slotType', { n: i + 1 })}
        renderItem={(slot, update, i) => (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <Field
              label={t('worldProfiles.slots.id', { n: i + 1 })}
              value={slot.id}
              onChange={(id) => update({ ...slot, id })}
              error={errors[`module_slot_types.${i}.id`]}
              hint={t('worldProfiles.idHint')}
              placeholder={t('worldProfiles.slots.idExample')}
              maxLength={ID_MAX}
            />
            <Field
              label={t('worldProfiles.slots.label', { n: i + 1 })}
              value={slot.label}
              onChange={(label) => update({ ...slot, label })}
              error={errors[`module_slot_types.${i}.label`]}
              hint={t('worldProfiles.slots.labelHint')}
              placeholder={t('worldProfiles.slots.labelExample')}
              maxLength={LABEL_MAX}
              lang={profile.language}
            />
            <Field
              label={t('worldProfiles.slots.description', { n: i + 1 })}
              value={slot.description ?? ''}
              onChange={(description) => update({ ...slot, description })}
              hint={t('worldProfiles.slots.descriptionHint')}
              maxLength={TEXT_MAX}
              lang={profile.language}
            />
          </div>
        )}
      />
    </fieldset>
  )
}
