import { useId } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'
import { useScene } from '../../api/queries/adventure'
import { useParty, useSetPartyMember, type Actor } from '../../api/queries/people'
import { Button, buttonClass } from '../../design/primitives/Button'
import { EmptyState } from '../../design/primitives/EmptyState'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Meter } from '../../design/primitives/Meter'
import { Panel } from '../../design/primitives/Panel'
import { Skeleton } from '../../design/primitives/Skeleton'
import { whole } from '../../lib/numbers'

/**
 * Route `/campaigns/:campaignId/party` (FP-142, legacy party tab): who travels with the player, and who
 * at this place could join (FP-041). The backend decides who may join (422 otherwise).
 */
export function PartyPage() {
  const { campaignId = '' } = useParams()
  const { t } = useTranslation()
  const party = useParty(campaignId)
  const scene = useScene(campaignId)
  const change = useSetPartyMember(campaignId)
  const language = scene.data?.language ?? 'en'
  const memberIds = new Set(party.data?.map((member) => member.id))
  const candidates = scene.data?.present.filter((actor) => !memberIds.has(actor.id) && !actor.is_hostile) ?? []
  const act = (actorId: string, member: boolean) => !change.isPending && change.mutate({ actorId, member })

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-3xl">{t('party.title')}</h1>
      {change.isError && <ErrorState error={change.error} />}
      {party.isPending && <Skeleton lines={4} />}
      {party.isError && <ErrorState error={party.error} onRetry={() => void party.refetch()} />}
      {party.isSuccess &&
        (party.data.length === 0 ? (
          <EmptyState title={t('party.empty')} description={t('party.emptyHint')} />
        ) : (
          <ul className="grid gap-4 md:grid-cols-2">
            {party.data.map((member) => (
              <MemberCard
                key={member.id}
                campaignId={campaignId}
                member={member}
                maxHealth={scene.data?.max_health[member.id]}
                language={language}
                onDismiss={() => act(member.id, false)}
              />
            ))}
          </ul>
        ))}
      {candidates.length > 0 && (
        <Panel heading={t('party.here')}>
          <ul className="flex flex-col gap-2">
            {candidates.map((actor) => (
              <li key={actor.id} className="flex flex-wrap items-center justify-between gap-2">
                <span lang={language} className="font-semibold">
                  {actor.name}
                </span>
                <Button
                  variant="secondary"
                  aria-label={t('party.inviteOf', { name: actor.name })}
                  aria-disabled={change.isPending}
                  onClick={() => act(actor.id, true)}
                >
                  {t('party.invite')}
                </Button>
              </li>
            ))}
          </ul>
        </Panel>
      )}
    </div>
  )
}

interface MemberCardProps {
  campaignId: string
  member: Actor
  /** From the scene; members travel with the player, so they are present. */
  maxHealth: number | undefined
  language: string
  onDismiss: () => void
}

function MemberCard({ campaignId, member, maxHealth, language, onDismiss }: MemberCardProps) {
  const { t, i18n } = useTranslation()
  const headingId = useId()
  const kind = [member.race, member.class_name].filter(Boolean).join(' · ')
  return (
    <li>
      <article aria-labelledby={headingId} className="flex flex-col gap-3 rounded-lg border border-border-subtle bg-surface-raised p-5 shadow-raised">
        <div>
          <h2 id={headingId} lang={language} className="text-xl">
            {member.name}
          </h2>
          <p className="font-ui text-sm text-text-muted">
            {t('character.level', { level: member.level })}
            {kind && (
              <>
                {' · '}
                <span lang={language}>{kind}</span>
              </>
            )}
          </p>
          {member.short_description && (
            <p lang={language} className="text-sm">
              {member.short_description}
            </p>
          )}
        </div>
        {maxHealth !== undefined && (
          <Meter
            label={t('adventure.scene.healthOf', { name: member.name })}
            value={member.health}
            max={maxHealth}
            valueText={t('adventure.scene.healthValue', { value: whole(member.health, i18n.language), max: whole(maxHealth, i18n.language) })}
            tone="danger"
          />
        )}
        <div className="flex flex-wrap gap-3">
          <Link
            to={`/campaigns/${encodeURIComponent(campaignId)}/characters/${encodeURIComponent(member.id)}`}
            aria-label={t('party.sheetOf', { name: member.name })}
            className={buttonClass('secondary')}
          >
            {t('party.sheet')}
          </Link>
          <Button variant="ghost" aria-label={t('party.dismissOf', { name: member.name })} onClick={onDismiss}>
            {t('party.dismiss')}
          </Button>
        </div>
      </article>
    </li>
  )
}
