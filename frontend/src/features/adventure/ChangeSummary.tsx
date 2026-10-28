import { useId } from 'react'
import { useTranslation } from 'react-i18next'
import type { TurnRecord } from '../../api/sse'
import { useQuests } from '../../api/queries/adventure'
import { usePreference } from '../../design/preferences/usePreference'
import { groupChanges } from './changes'
import { describeChange, type NameOf } from './describeChange'

/**
 * FP-026: what the turn changed, grouped (items, health, needs, quests …). Rejected proposals show only
 * with the debug details switched on (settings).
 */
export function ChangeSummary({ campaignId, turn, nameOf }: { campaignId: string; turn: TurnRecord; nameOf: NameOf }) {
  const [debug] = usePreference('debug-details')
  return (
    <>
      <Applied campaignId={campaignId} turn={turn} nameOf={nameOf} />
      {debug && <Rejected turn={turn} />}
    </>
  )
}

/** Debug view (legacy turn-state diff drawer): each proposal the backend refused, with code and reason. */
function Rejected({ turn }: { turn: TurnRecord }) {
  const { t } = useTranslation()
  const headingId = useId()
  return (
    <section aria-labelledby={headingId} className="rounded-lg border border-dashed border-status-warning bg-surface-sunken p-4 font-ui text-sm">
      <h3 id={headingId} className="mb-2 text-base font-semibold">
        {t('adventure.changes.rejected', { count: turn.rejected.length })}
      </h3>
      {turn.rejected.length === 0 ? (
        <p className="text-text-muted">{t('adventure.changes.noneRejected')}</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {turn.rejected.map((item, index) => (
            <li key={index}>
              <code>{item.code}</code> — <span lang="en">{item.reason}</span>
              <pre className="mt-1 overflow-x-auto whitespace-pre-wrap break-all text-xs text-text-muted">{JSON.stringify(item.change)}</pre>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function Applied({ campaignId, turn, nameOf }: { campaignId: string; turn: TurnRecord; nameOf: NameOf }) {
  const { t, i18n } = useTranslation()
  const quests = useQuests(campaignId).data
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
                {describeChange(change, t, nameOf, i18n.language, quests)}
              </dd>
            ))}
          </div>
        ))}
      </dl>
    </section>
  )
}
