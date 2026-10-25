import { useId } from 'react'
import { useTranslation } from 'react-i18next'
import { useForgetAbility, type Actor } from '../../api/queries/character'
import { AbilityType } from '../../design/game/AbilityType'
import { AbilityEditor } from './AbilityEditor'
import { ConfirmAction } from './ConfirmAction'

type Ability = Actor['abilities'][number]

interface AbilityGroupProps {
  type: string
  abilities: Ability[]
  language: string
  /** The player's own sheet: each ability can be edited there. */
  campaignId?: string
}

/** FP-034: the known abilities of one type, as a labelled list. */
export function AbilityGroup({ type, abilities, language, campaignId }: AbilityGroupProps) {
  const { t } = useTranslation()
  const id = useId()
  return (
    <section>
      <h3 id={id} className="mb-2 font-ui font-semibold">
        {type ? t(`abilities.types.${type}`, { defaultValue: type }) : t('abilities.untyped')}
      </h3>
      <ul aria-labelledby={id} className="grid gap-3 md:grid-cols-2">
        {abilities.map((ability) => (
          <li key={ability.name} className="flex flex-col gap-1">
            <span lang={language} className="font-semibold">
              {ability.name}
            </span>
            <AbilityType type={ability.type} />
            {ability.short_description && (
              <p lang={language} className="text-sm font-semibold">
                {ability.short_description}
              </p>
            )}
            {ability.description && (
              <p lang={language} className="text-sm">
                {ability.description}
              </p>
            )}
            {campaignId && (
              <div className="flex flex-wrap gap-2">
                <AbilityEditor campaignId={campaignId} ability={ability} language={language} />
                <ForgetAbility campaignId={campaignId} name={ability.name} />
              </div>
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}

function ForgetAbility({ campaignId, name }: { campaignId: string; name: string }) {
  const { t } = useTranslation()
  const forget = useForgetAbility(campaignId)
  return (
    <ConfirmAction
      label={t('abilities.forget')}
      ariaLabel={t('abilities.forgetOf', { name })}
      title={t('abilities.forgetTitle', { name })}
      description={t('abilities.forgetDescription')}
      confirmLabel={t('abilities.forget')}
      action={{ ...forget, mutate: (_, options) => forget.mutate(name, options) }}
    />
  )
}
