import { useId, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import type { CalendarView, SceneView } from '../../api/queries/adventure'
import { Badge } from '../../design/primitives/Badge'
import { Button } from '../../design/primitives/Button'
import { clockParts } from '../../lib/gameTime'
import { CampaignThemeSelect } from './CampaignThemeSelect'
import { ExitList } from './ExitList'

interface ScenePanelProps {
  scene: SceneView
  calendar: CalendarView | undefined
  onMove: (exitId: string) => void
  /** FP-042: takes the whole stack into the player's inventory. */
  onPickUp: (thingId: string, count: number) => void
  busy: boolean
  moving: string | null
}

/** The current scene (FP-140): time, place, people, things and the exits as actions. */
export function ScenePanel({ scene, calendar, onMove, onPickUp, busy, moving }: ScenePanelProps) {
  const { t, i18n } = useTranslation()
  const lang = scene.language
  return (
    <div className="flex flex-col gap-5 font-ui">
      {calendar && <GameTime calendar={calendar} scene={scene} language={i18n.language} />}
      <div>
        <h2 lang={lang} className="text-2xl">
          {scene.location.name}
        </h2>
        {scene.region && (
          <p lang={lang} className="text-sm text-text-muted">
            {scene.region.name}
          </p>
        )}
        {scene.location.description && (
          <p lang={lang} className="mt-2 font-narrative">
            {scene.location.description}
          </p>
        )}
      </div>
      <Block title={t('adventure.scene.exits')}>
        <ExitList exits={scene.exits} language={lang} onMove={onMove} busy={busy} moving={moving} />
      </Block>
      <Block title={t('adventure.scene.people')}>
        {scene.present.length === 0 ? (
          <p className="text-sm text-text-muted">{t('adventure.scene.nobody')}</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {scene.present.map((actor) => (
              <li key={actor.id} lang={lang}>
                <span className="font-semibold">{actor.name}</span>{' '}
                {actor.is_hostile && <Badge tone="danger">{t('adventure.scene.hostile')}</Badge>}
                {actor.short_description && <p className="text-sm text-text-muted">{actor.short_description}</p>}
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
              <li key={thing.id} className="flex min-h-11 items-center justify-between gap-2">
                <span lang={lang}>{t('adventure.scene.thing', { name: thing.name, count })}</span>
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
              </li>
            ))}
          </ul>
        )}
      </Block>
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

function GameTime({ calendar, scene, language }: { calendar: CalendarView; scene: SceneView; language: string }) {
  const { t } = useTranslation()
  const parts = clockParts(calendar.calendar, scene.clock, language)
  return (
    <p className="text-sm">
      <span className="font-semibold">{t('adventure.time.at', { ...parts })}</span>{' '}
      <span className="text-text-muted">{t(`adventure.segment.${scene.clock.segment}`)}</span>
      {parts.holiday && <span className="block text-accent-highlight">{parts.holiday}</span>}
    </p>
  )
}
