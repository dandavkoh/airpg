import { useId, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'
import type { CalendarView, SceneView } from '../../api/queries/adventure'
import { EntityTooltip } from '../../design/game/EntityTooltip'
import { LoadMeter } from '../../design/game/LoadMeter'
import { NeedMeters } from '../../design/game/NeedMeters'
import { Picture } from '../../design/game/Picture'
import { ItemName } from '../../design/game/ItemName'
import { RarityBadge } from '../../design/game/Rarity'
import { Badge } from '../../design/primitives/Badge'
import { Button } from '../../design/primitives/Button'
import { Meter } from '../../design/primitives/Meter'
import { withItemDialog } from '../../lib/itemDialogs'
import { whole } from '../../lib/numbers'
import { CampaignThemeSelect } from '../../design/theme/CampaignThemeSelect'
import { ExitList } from './ExitList'
import { Trackers } from './Trackers'
import { GameClock } from './GameClock'
import { InitiativeTracker } from './Initiative'

interface ScenePanelProps {
  campaignId: string
  scene: SceneView
  calendar: CalendarView | undefined
  onMove: (exitId: string) => void
  /** FP-042: takes the whole stack into the player's inventory. */
  onPickUp: (thingId: string, count: number) => void
  busy: boolean
  moving: string | null
}

/** The current scene (FP-140): time, place, people, things and the exits as actions. */
export function ScenePanel({ campaignId, scene, calendar, onMove, onPickUp, busy, moving }: ScenePanelProps) {
  const { t, i18n } = useTranslation()
  const [, setParams] = useSearchParams()
  // FP-155: the item dialogs live in the campaign layout and open by search parameter
  const openDialog = (open: Parameters<typeof withItemDialog>[1]) => setParams((current) => withItemDialog(current, open))
  const lang = scene.language
  // FP-095: the maximum comes from the backend; nothing is derived here
  const health = (value: number, max: number | undefined) =>
    max === undefined ? whole(value, i18n.language) : t('adventure.scene.healthValue', { value: whole(value, i18n.language), max: whole(max, i18n.language) })
  return (
    <div className="flex flex-col gap-5 font-ui">
      {scene.combat ? (
        <InitiativeTracker
          combat={scene.combat}
          playerId={scene.player.id}
          nameOf={(id) => (id === scene.player.id ? scene.player.name : (scene.present.find((a) => a.id === id)?.name ?? id ?? ''))}
          down={new Set(scene.present.filter((a) => a.is_dead || a.is_incapacitated).map((a) => a.id))}
        />
      ) : (
        scene.in_combat && (
          <p>
            <Badge tone="danger" icon="⚔">
              {t('adventure.scene.inCombat')}
            </Badge>
          </p>
        )
      )}
      {calendar && <GameClock calendar={calendar} scene={scene} />}
      <Meter
        label={t('adventure.scene.yourHealth')}
        value={scene.player.health}
        max={scene.max_health[scene.player.id] ?? scene.player.health}
        valueText={health(scene.player.health, scene.max_health[scene.player.id])}
        tone="danger"
      />
      {(scene.needs ?? []).length > 0 && (
        <section aria-label={t('adventure.scene.needs')} className="flex flex-col gap-2">
          <NeedMeters needs={scene.needs ?? []} />
        </section>
      )}
      {scene.load.overloaded && <LoadMeter load={scene.load} />}
      <div>
        <div className="flex items-center gap-3">
          <Picture kind="location" id={scene.location.id} name={scene.location.name} imageId={scene.location.image_id} />
          <h2 lang={lang} className="text-2xl">
            {scene.location.name}
          </h2>
        </div>
        {scene.region && (
          <p lang={lang} className="text-sm text-text-muted">
            {/* FP-061: the regions around this one, e.g. "Goldshire › The Golden Inn" */}
            {[...(scene.region_path ?? []).map((region) => region.name), scene.region.name].join(' › ')}
          </p>
        )}
        {scene.location.description && (
          <p lang={lang} className="mt-2 font-narrative">
            {scene.location.description}
          </p>
        )}
      </div>
      <Block title={t('adventure.scene.people')}>
        {scene.present.length === 0 ? (
          <p className="text-sm text-text-muted">{t('adventure.scene.nobody')}</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {scene.present.map((actor) => (
              <li key={actor.id} lang={lang}>
                <div className="flex items-center gap-2">
                  <Picture kind="actor" id={actor.id} name={actor.name} imageId={actor.image_id} />
                  <EntityTooltip campaignId={campaignId} kind="actor" id={actor.id} language={lang}>
                    <Link
                      to={`characters/${encodeURIComponent(actor.id)}`}
                      aria-label={t('adventure.scene.sheetOf', { name: actor.name })}
                      className="font-semibold text-text-primary underline decoration-dotted underline-offset-4 hover:text-accent-action"
                    >
                      {actor.name}
                    </Link>
                  </EntityTooltip>
                </div>
                {actor.is_dead && <Badge tone="danger">{t('adventure.scene.dead')}</Badge>}
                {actor.is_incapacitated && <Badge>{t('adventure.scene.incapacitated')}</Badge>}
                {actor.is_hostile && !actor.is_dead && <Badge tone="danger">{t('adventure.scene.hostile')}</Badge>}
                {!actor.is_hostile && !actor.is_dead && !actor.is_incapacitated && actor.willing_to_trade !== false && (
                  <Button variant="ghost" aria-label={t('adventure.scene.tradeWith', { name: actor.name })} onClick={() => openDialog({ trade: actor.id })}>
                    {t('adventure.scene.trade')}
                  </Button>
                )}
                {actor.short_description && <p className="text-sm text-text-muted">{actor.short_description}</p>}
                <Meter
                  label={t('adventure.scene.healthOf', { name: actor.name })}
                  value={actor.health}
                  max={scene.max_health[actor.id] ?? actor.health}
                  valueText={health(actor.health, scene.max_health[actor.id])}
                  tone="danger"
                />
              </li>
            ))}
          </ul>
        )}
      </Block>
      <Block title={t('adventure.scene.things')}>
        {scene.things.length === 0 ? (
          <p className="text-sm text-text-muted">{t('adventure.scene.nothing')}</p>
        ) : (
          <ul className="flex flex-col gap-1">
            {scene.things.map(({ thing, count }) => (
              <li key={thing.id} className="flex min-h-11 flex-wrap items-center justify-between gap-2">
                <span className="flex flex-wrap items-center gap-2">
                  <ItemName id={thing.id} label={t('adventure.scene.thing', { name: thing.name, count })} rarity={thing.rarity} language={lang} />
                  {thing.kind === 'item' && <RarityBadge rarity={thing.rarity} />}
                </span>
                <span className="flex flex-wrap gap-1">
                {thing.is_container && (
                  <Button variant="ghost" aria-label={t('adventure.scene.openThing', { name: thing.name })} onClick={() => openDialog({ container: thing.id })}>
                    {t('adventure.scene.open')}
                  </Button>
                )}
                {(thing.is_crafting_station || thing.is_processing_station) && (
                  <Button
                    variant="ghost"
                    aria-label={t('adventure.scene.useStation', { name: thing.name })}
                    onClick={() => openDialog({ craft: thing.is_crafting_station ? 'craft' : 'process', station: thing.id })}
                  >
                    {t('adventure.scene.use')}
                  </Button>
                )}
                {thing.is_harvestable && (
                  <Button variant="ghost" aria-label={t('adventure.scene.harvestThing', { name: thing.name })} onClick={() => openDialog({ craft: 'harvest', target: thing.id })}>
                    {t('adventure.scene.harvest')}
                  </Button>
                )}
                {thing.kind === 'item' && (
                  <Button
                    variant="ghost"
                    aria-label={t('adventure.scene.pickUpItem', { name: thing.name })}
                    aria-disabled={busy}
                    onClick={() => !busy && onPickUp(thing.id, count)}
                  >
                    {t('adventure.scene.pickUp')}
                  </Button>
                )}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Block>
      <Block title={t('adventure.scene.exits')}>
        <ExitList campaignId={campaignId} exits={scene.exits} language={lang} onMove={onMove} busy={busy} moving={moving} />
      </Block>
      <Block title={t('trackers.title')}>
        <Trackers campaignId={campaignId} trackers={scene.trackers ?? []} language={lang} />
      </Block>
      <div>
        <Button variant="secondary" onClick={() => openDialog({ craft: 'craft' })}>
          {t('adventure.scene.craft')}
        </Button>
      </div>
      <CampaignThemeSelect />
    </div>
  )
}

function Block({ title, children }: { title: string; children: ReactNode }) {
  const id = useId()
  return (
    <section aria-labelledby={id}>
      <h3 id={id} className="mb-2 text-base font-semibold text-text-muted">
        {title}
      </h3>
      {children}
    </section>
  )
}
