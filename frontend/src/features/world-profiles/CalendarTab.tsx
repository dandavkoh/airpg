import { useTranslation } from 'react-i18next'
import { useDefaultCalendar, useGenerateCalendar, type Calendar, type StartProfile } from '../../api/queries/worldProfiles'
import { Button } from '../../design/primitives/Button'
import { ErrorState } from '../../design/primitives/ErrorState'
import { formatHour, startDateOf, startTimeOf, type StartDate } from '../../lib/calendar'
import { CalendarEditor } from './CalendarEditor'
import { SelectField } from '../../design/forms/SelectField'
import { errorsUnder } from './sections'

const HOURS = Array.from({ length: 24 }, (_, hour) => hour)

interface CalendarTabProps {
  draft: StartProfile
  onChange: (update: (old: StartProfile) => StartProfile) => void
  errors: Record<string, string>
}

/** FP-070: the profile's calendar (Gregorian default, AI-generated or by hand) and the start of a new game. */
export function CalendarTab({ draft, onChange, errors }: CalendarTabProps) {
  const { t, i18n } = useTranslation()
  const gregorian = useDefaultCalendar()
  const generate = useGenerateCalendar()
  const { calendar } = draft
  const language = draft.profile.language ?? 'en'
  const setCalendar = (next: Calendar) => onChange((old) => ({ ...old, calendar: next }))
  const date = startDateOf(calendar, draft.start_time ?? { day_index: 0, minute: 0 })
  const setDate = (next: StartDate) => onChange((old) => ({ ...old, start_time: startTimeOf(old.calendar, next) }))
  const days = Array.from({ length: calendar.months[date.month]?.days ?? 1 }, (_, i) => i + 1)
  const busy = gregorian.isPending || generate.isPending
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap gap-3">
        <Button variant="secondary" aria-disabled={busy} onClick={() => !busy && gregorian.mutate(undefined, { onSuccess: setCalendar })}>
          {t('worldProfiles.calendar.gregorian')}
        </Button>
        <Button
          variant="secondary"
          aria-disabled={busy}
          onClick={() => !busy && generate.mutate(draft.profile, { onSuccess: setCalendar })}
        >
          {generate.isPending ? t('worldProfiles.calendar.generating') : t('worldProfiles.calendar.generate')}
        </Button>
      </div>
      <p className="text-sm text-text-muted">{t('worldProfiles.calendar.hint')}</p>
      {gregorian.isError && <ErrorState error={gregorian.error} />}
      {generate.isError && <ErrorState error={generate.error} />}
      <fieldset className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <legend className="mb-2 font-ui text-lg font-semibold">{t('worldProfiles.calendar.start')}</legend>
        <SelectField
          label={t('worldProfiles.calendar.startMonth')}
          value={String(date.month)}
          onChange={(month) => setDate({ ...date, month: Number(month), day: Math.min(date.day, calendar.months[Number(month)]?.days ?? 1) })}
          options={calendar.months.map((month, index) => ({ value: String(index), label: month.name }))}
          lang={language}
        />
        <SelectField
          label={t('worldProfiles.calendar.startDay')}
          value={String(date.day)}
          onChange={(day) => setDate({ ...date, day: Number(day) })}
          options={days.map((day) => ({ value: String(day), label: String(day) }))}
        />
        <SelectField
          label={t('worldProfiles.calendar.startHour')}
          value={String(date.hour)}
          onChange={(hour) => setDate({ ...date, hour: Number(hour) })}
          options={HOURS.map((hour) => ({ value: String(hour), label: formatHour(hour, i18n.language) }))}
          error={errors['start_time.day_index'] ?? errors['start_time.minute']}
        />
      </fieldset>
      <CalendarEditor calendar={calendar} onChange={setCalendar} errors={errorsUnder(errors, 'calendar')} language={language} />
    </div>
  )
}
