import { useTranslation } from 'react-i18next'
import { Link, useParams, useSearchParams } from 'react-router'
import { useScene } from '../../api/queries/adventure'
import { useAbilitySelection, useIncreaseAttribute, useIncreaseSkill, useSheet, type CharacterSheet } from '../../api/queries/character'
import { useActorSheet } from '../../api/queries/people'
import { useGameMaster } from '../../api/queries/rules'
import { Button, buttonClass } from '../../design/primitives/Button'
import { ErrorState } from '../../design/primitives/ErrorState'
import { LoadMeter } from '../../design/game/LoadMeter'
import { NeedMeters } from '../../design/game/NeedMeters'
import { Picture } from '../../design/game/Picture'
import { Meter } from '../../design/primitives/Meter'
import { Panel } from '../../design/primitives/Panel'
import { Skeleton } from '../../design/primitives/Skeleton'
import { CHOICE_PARAM } from '../../lib/choice'
import { Equipment } from './Equipment'
import { whole } from '../../lib/numbers'
import { About } from './About'
import { AbilityEditor } from './AbilityEditor'
import { AbilityGroup } from './AbilityGroup'
import { LimitNote } from './LimitNote'
import { groupByType } from '../../design/game/abilityGroups'
import { Implants } from './Implants'
import { ResetButton } from './ResetButton'
import { Spells } from './Spells'
import { StatusEffects } from './StatusEffects'
import { ValueTable } from './ValueTable'

/**
 * Route `/campaigns/:campaignId/character` (FP-141): values, needs, status, abilities, gear. The same page
 * shows any other visible character read-only at `…/characters/:actorId` (FP-142, legacy NPC view).
 */
export function CharacterPage() {
  const { campaignId = '', actorId } = useParams()
  return actorId ? <OtherSheet campaignId={campaignId} actorId={actorId} /> : <PlayerSheet campaignId={campaignId} />
}

function PlayerSheet({ campaignId }: { campaignId: string }) {
  return <SheetPage campaignId={campaignId} sheet={useSheet(campaignId)} readOnly={false} />
}

function OtherSheet({ campaignId, actorId }: { campaignId: string; actorId: string }) {
  return <SheetPage campaignId={campaignId} sheet={useActorSheet(campaignId, actorId)} readOnly />
}

interface SheetPageProps {
  campaignId: string
  sheet: ReturnType<typeof useSheet>
  readOnly: boolean
}

function SheetPage({ campaignId, sheet, readOnly }: SheetPageProps) {
  const { t } = useTranslation()
  const language = useScene(campaignId).data?.language ?? 'en'

  if (sheet.isError) {
    return (
      <>
        <h1 className="text-2xl">{t('character.title')}</h1>
        <ErrorState error={sheet.error} onRetry={() => void sheet.refetch()} />
      </>
    )
  }
  if (!sheet.data) {
    return (
      <>
        <h1 className="text-2xl">{t('character.title')}</h1>
        <Skeleton lines={8} />
      </>
    )
  }
  return <Sheet campaignId={campaignId} sheet={sheet.data} language={language} readOnly={readOnly} />
}

interface SheetProps {
  campaignId: string
  sheet: CharacterSheet
  language: string
  /** Another character: nothing to spend, wear or choose. */
  readOnly: boolean
}

function Sheet({ campaignId, sheet, language, readOnly }: SheetProps) {
  const { t, i18n } = useTranslation()
  const { player } = sheet
  const ui = i18n.language
  const raise = useIncreaseSkill(campaignId)
  const free = sheet.points.skill_remaining
  const raiseAttribute = useIncreaseAttribute(campaignId)
  const freeAttributes = sheet.points.attribute_remaining
  const kind = [player.race, player.class_name].filter(Boolean).join(' · ')
  const gameMaster = useGameMaster(campaignId)

  return (
    <div className="flex flex-col gap-4">
      <header className="flex flex-wrap items-center gap-4">
        <Picture kind="actor" id={player.id} name={player.name} imageId={player.image_id} size="portrait" />
        <div className="flex flex-col gap-1">
        <h1 lang={language} className="text-3xl">
          {player.name}
        </h1>
        <p className="font-ui text-text-muted">
          {t('character.level', { level: player.level })}
          {kind && (
            <>
              {' · '}
              <span lang={language}>{kind}</span>
            </>
          )}
        </p>
        {readOnly && gameMaster && (
          // FP-050: NPC editing lives with the game master tools
          <Link
            to={`/campaigns/${encodeURIComponent(campaignId)}/game-master?npc=${encodeURIComponent(player.id)}`}
            className={buttonClass('secondary', 'self-start')}
          >
            {t('gm.npcs.editOf', { name: player.name })}
          </Link>
        )}
        </div>
      </header>
      {readOnly ? (
        <About campaignId={campaignId} sheet={sheet} language={language} />
      ) : (
        <>
          <PendingAbilities campaignId={campaignId} />
          <WaitingSpells count={player.pending_spells.length} />
        </>
      )}
      <div className="grid gap-4 md:grid-cols-2">
        <Panel heading={t('character.condition')}>
          <div className="flex flex-col gap-3">
            <Meter
              label={t('character.health')}
              value={player.health}
              max={sheet.max_health}
              valueText={t('character.ofMax', { value: whole(player.health, ui), max: whole(sheet.max_health, ui) })}
              tone="danger"
            />
            <Meter
              label={t('character.experience')}
              value={player.experience}
              max={sheet.xp_threshold}
              valueText={t('character.ofMax', {
                value: whole(player.experience, ui),
                max: whole(sheet.xp_threshold, ui),
              })}
              tone="ai"
            />
            <NeedMeters needs={sheet.needs} />
            <LoadMeter load={sheet.load} />
          </div>
        </Panel>
        <StatusEffects campaignId={readOnly ? undefined : campaignId} effects={player.status_effects} language={language} />
      </div>
      <Equipment campaignId={campaignId} sheet={sheet} language={language} readOnly={readOnly} />
      <Implants campaignId={campaignId} sheet={sheet} language={language} readOnly={readOnly} />
      <Panel heading={t('character.abilities')}>
        {!readOnly && <LimitNote campaignId={campaignId} kind="abilities" count={player.abilities.length} />}
        {player.abilities.length === 0 ? (
          <p className="text-text-muted">{t('character.noAbilities')}</p>
        ) : (
          <div className="flex flex-col gap-4">
            {groupByType(player.abilities).map((group) => (
              <AbilityGroup
                key={group.type}
                type={group.type}
                abilities={group.abilities}
                language={language}
                campaignId={readOnly ? undefined : campaignId}
              />
            ))}
          </div>
        )}
        {!readOnly && (
          <div className="mt-3 flex flex-wrap items-start gap-3">
            <AbilityEditor campaignId={campaignId} language={language} />
            {player.abilities.length > 0 && <ResetButton campaignId={campaignId} kind="abilities" />}
          </div>
        )}
      </Panel>
      <Spells campaignId={campaignId} sheet={sheet} language={language} readOnly={readOnly} />
      <div className="grid gap-4 md:grid-cols-2">
        <Panel heading={t('character.attributes')}>
          {!readOnly && <p className="mb-2 font-ui text-sm">{t('character.freeAttributePoints', { count: freeAttributes })}</p>}
          <ValueTable
            caption={t('character.attributes')}
            lines={sheet.attributes}
            action={readOnly ? undefined : (line) => (
              <Button
                variant="ghost"
                className="px-2"
                aria-label={t('character.raise', { name: line.label })}
                aria-disabled={freeAttributes <= 0 || raiseAttribute.isPending}
                onClick={() => freeAttributes > 0 && !raiseAttribute.isPending && raiseAttribute.mutate(line.id)}
              >
                <span aria-hidden="true">+</span>
              </Button>
            )}
          />
          {raiseAttribute.isError && <ErrorState error={raiseAttribute.error} />}
          {!readOnly && (
            <div className="mt-3">
              <ResetButton campaignId={campaignId} kind="points" />
            </div>
          )}
        </Panel>
        <Panel heading={t('character.skills')}>
          {!readOnly && <p className="mb-2 font-ui text-sm">{t('character.freeSkillPoints', { count: free })}</p>}
          <ValueTable
            caption={t('character.skills')}
            lines={sheet.skills}
            action={readOnly ? undefined : (line) => (
              <Button
                variant="ghost"
                className="px-2"
                aria-label={t('character.raise', { name: line.label })}
                aria-disabled={free <= 0 || raise.isPending}
                onClick={() => free > 0 && !raise.isPending && raise.mutate(line.id)}
              >
                <span aria-hidden="true">+</span>
              </Button>
            )}
          />
          {raise.isError && <ErrorState error={raise.error} />}
        </Panel>
      </div>
    </div>
  )
}

/** FP-034: shown only while a level waits for its abilities; opens the choice dialog. */
function PendingAbilities({ campaignId }: { campaignId: string }) {
  const { t } = useTranslation()
  const selection = useAbilitySelection(campaignId)
  const [, setParams] = useSearchParams()
  if (!selection.data) return null
  return (
    <div role="status" className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-accent-action bg-surface-raised p-4">
      <p>{t('abilities.waiting', { level: selection.data.level })}</p>
      <Button onClick={() => setParams({ [CHOICE_PARAM]: 'ability_selection' })}>{t('abilities.open')}</Button>
    </div>
  )
}

/** FP-182: shown only while a spell learned at the limit waits; opens the choice dialog. */
function WaitingSpells({ count }: { count: number }) {
  const { t } = useTranslation()
  const [, setParams] = useSearchParams()
  if (count === 0) return null
  return (
    <div role="status" className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-accent-action bg-surface-raised p-4">
      <p>{t('spellSwap.waiting', { count })}</p>
      <Button onClick={() => setParams({ [CHOICE_PARAM]: 'spell_swap' })}>{t('spellSwap.open')}</Button>
    </div>
  )
}
