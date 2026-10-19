import { useTranslation } from 'react-i18next'
import type { CalendarView, SceneView } from '../../api/queries/adventure'
import { clockParts } from '../../lib/gameTime'

interface GameClockProps {
  calendar: CalendarView
  scene: SceneView
}

/**
 * Date, time of day, season and local weather (FP-070, FP-071). Every name comes from the world calendar
 * or the region by index; numbers and the clock are formatted with `Intl` in the UI language.
 */
export function GameClock({ calendar, scene }: GameClockProps) {
  const { t, i18n } = useTranslation()
  const parts = clockParts(calendar.calendar, scene.clock, i18n.language)
  const season = calendar.calendar.seasons[scene.clock.date.season]?.name
  const yearName = calendar.calendar.year_name
  const year = yearName
    ? t('adventure.time.yearNamed', { year: parts.year, name: yearName })
    : t('adventure.time.year', { year: parts.year })
  return (
    <div role="group" aria-label={t('adventure.time.label')} className="flex flex-col gap-1 text-sm">
      <p>
        <span className="font-semibold">{t('adventure.time.at', { ...parts })}</span>{' '}
        <span className="text-text-muted">{t(`adventure.segment.${scene.clock.segment}`)}</span>
      </p>
      <p lang={scene.language} className="text-text-muted">
        {year}
        {season && <> · {t('adventure.time.season', { name: season })}</>}
      </p>
      {parts.holiday && (
        <p lang={scene.language} className="text-accent-highlight">
          {parts.holiday}
        </p>
      )}
      {scene.clock.lighting && (
        <p lang={scene.language} className="font-narrative">
          {scene.clock.lighting}
        </p>
      )}
      <Weather scene={scene} />
    </div>
  )
}

function Weather({ scene }: { scene: SceneView }) {
  const { t } = useTranslation()
  const { exposure, weather } = scene.weather
  if (exposure === 'none') return <p className="text-text-muted">{t('adventure.weather.indoors')}</p>
  if (!weather) return <p className="text-text-muted">{t('adventure.weather.none')}</p>
  return (
    <p lang={scene.language}>
      <span className="font-semibold">
        {t('adventure.weather.now', { name: weather.name, exposure: t(`adventure.weather.${exposure}`) })}
      </span>
      {weather.description && <span className="block text-text-muted">{weather.description}</span>}
    </p>
  )
}
