import { useId } from 'react'
import { useTranslation } from 'react-i18next'
import type { TurnRecord } from '../../api/sse'
import { groupChanges } from './changes'
import { describeChange, type NameOf } from './describeChange'

/** FP-026: what the turn changed, grouped (items, health, needs, quests …); rejected proposals stay out. */
export function ChangeSummary({ turn, nameOf }: { turn: TurnRecord; nameOf: NameOf }) {
  const { t, i18n } = useTranslation()
  const headingId = useId()
  const groups = groupChanges(turn)
  if (groups.length === 0) return null
  return (
    <section aria-labelledby={headingId} className="rounded-lg border border-border-subtle bg-surface-sunken p-4 font-ui">
      <h3 id={headingId} className="mb-2 text-base font-semibold">
        {t('adventure.changes.title')}
      </h3>
      <dl className="flex flex-col gap-2 text-sm">
        {groups.map((group) => (
          <div key={group.category}>
            <dt className="text-text-muted">{t(`adventure.changes.${group.category}`)}</dt>
            {group.changes.map((change, index) => (
              <dd key={index} className="ms-3">
                {describeChange(change, t, nameOf, i18n.language)}
              </dd>
            ))}
          </div>
        ))}
      </dl>
    </section>
  )
}
