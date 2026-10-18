import { useTranslation } from 'react-i18next'
import type { WorldProfileEntry } from '../../api/queries/worldProfiles'
import { formatHour, startDateOf } from '../../lib/calendar'

/** "1 April, 08:00" from the profile's start time and its own calendar (world data, not translated). */
export function StartDate({ entry }: { entry: WorldProfileEntry }) {
  const { t, i18n } = useTranslation()
  const date = startDateOf(entry.calendar, entry.start_time)
  return (
    <>
      {t('newGame.startDate', {
        day: date.day,
        month: entry.calendar.months[date.month]?.name ?? '',
        time: formatHour(date.hour, i18n.language),
      })}
    </>
  )
}
