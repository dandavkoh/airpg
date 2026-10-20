import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import type { Calendar } from '../../api/queries/worldProfiles'
import { Field } from '../../design/primitives/Field'
import type { components } from '../../api/schema'
import { ListEditor } from '../../design/forms/ListEditor'
import { NumberField } from '../../design/forms/NumberField'
import { SelectField } from '../../design/forms/SelectField'
import { clockOf, minuteOf } from './time'

type Month = components['schemas']['Month']
type Season = components['schemas']['Season']
type Holiday = components['schemas']['Holiday']
type Lighting = components['schemas']['TimeOfDayDescription']
type Segments = components['schemas']['DaySegments']

// the backend's defaults (`DaySegments`), for calendars sent without segments
const DEFAULT_SEGMENTS: Segments = { dawn: 360, day: 480, dusk: 1080, night: 1200 }
const SEGMENTS = ['dawn', 'day', 'dusk', 'night'] as const
const DEFAULT_MONTH_DAYS = 30

const newMonth = (): Month => ({ name: '', days: DEFAULT_MONTH_DAYS, season: 0 })
const newSeason = (): Season => ({
  name: '',
  description: '',
  start_month: 0,
  start_day: 1,
  day_length_minutes: 0,
  time_descriptions: [],
  vegetation: '',
  interior: '',
})
const newHoliday = (): Holiday => ({ name: '', description: '', month: 0, day: 1 })

interface CalendarEditorProps {
  calendar: Calendar
  onChange: (calendar: Calendar) => void
  /** Translated 422 messages by path inside the calendar, e.g. `months.1.days`. */
  errors: Record<string, string>
  /** Language of the world data (names are not translated). */
  language: string
}

/**
 * FP-070: months, weekdays, seasons, holidays and day segments. Months and holidays refer to seasons and
 * months by index, as the backend stores them; the backend checks every reference (422).
 */
export function CalendarEditor({ calendar, onChange, errors, language }: CalendarEditorProps) {
  const { t } = useTranslation()
  const set = (patch: Partial<Calendar>) => onChange({ ...calendar, ...patch })
  const monthOptions = calendar.months.map((month, index) => ({
    value: String(index),
    label: month.name || t('worldProfiles.item.month', { n: index + 1 }),
  }))
  const seasonOptions = calendar.seasons.map((season, index) => ({
    value: String(index),
    label: season.name || t('worldProfiles.item.season', { n: index + 1 }),
  }))
  return (
    <div className="flex flex-col gap-6">
      <Field
        label={t('worldProfiles.calendar.yearName')}
        value={calendar.year_name ?? ''}
        onChange={(year_name) => set({ year_name })}
        error={errors.year_name}
        lang={language}
      />
      <Section title={t('worldProfiles.calendar.months')} hint={t('worldProfiles.calendar.help.months')} error={errors.months}>
        <ListEditor
          items={calendar.months}
          onChange={(months) => set({ months })}
          create={newMonth}
          addLabel={t('worldProfiles.calendar.addMonth')}
          itemLabel={(i) => t('worldProfiles.item.month', { n: i + 1 })}
          renderItem={(month, update, i) => (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <Field
                label={t('worldProfiles.calendar.monthName', { n: i + 1 })}
                value={month.name}
                onChange={(name) => update({ ...month, name })}
                error={errors[`months.${i}.name`]}
                lang={language}
              />
              <NumberField
                label={t('worldProfiles.calendar.monthDays', { n: i + 1 })}
                value={month.days}
                onChange={(days) => update({ ...month, days: days ?? 0 })}
                error={errors[`months.${i}.days`]}
              />
              <SelectField
                label={t('worldProfiles.calendar.monthSeason', { n: i + 1 })}
                value={String(month.season)}
                onChange={(season) => update({ ...month, season: Number(season) })}
                options={seasonOptions}
                error={errors[`months.${i}.season`]}
                lang={language}
              />
            </div>
          )}
        />
      </Section>
      <Section title={t('worldProfiles.calendar.weekdays')} hint={t('worldProfiles.calendar.help.weekdays')} error={errors.weekdays}>
        <ListEditor
          items={calendar.weekdays}
          onChange={(weekdays) => set({ weekdays })}
          create={() => ''}
          addLabel={t('worldProfiles.calendar.addWeekday')}
          itemLabel={(i) => t('worldProfiles.item.weekday', { n: i + 1 })}
          renderItem={(weekday, update, i) => (
            <Field
              label={t('worldProfiles.calendar.weekdayName', { n: i + 1 })}
              value={weekday}
              onChange={update}
              error={errors[`weekdays.${i}`]}
              lang={language}
            />
          )}
        />
      </Section>
      <Section title={t('worldProfiles.calendar.seasons')} hint={t('worldProfiles.calendar.help.seasons')} error={errors.seasons}>
        <ListEditor
          items={calendar.seasons}
          onChange={(seasons) => set({ seasons })}
          create={newSeason}
          addLabel={t('worldProfiles.calendar.addSeason')}
          itemLabel={(i) => t('worldProfiles.item.season', { n: i + 1 })}
          renderItem={(season, update, i) => (
            <SeasonFields season={season} update={update} index={i} months={monthOptions} errors={errors} language={language} />
          )}
        />
      </Section>
      <Section title={t('worldProfiles.calendar.holidays')} hint={t('worldProfiles.calendar.help.holidays')}>
        <ListEditor
          items={calendar.holidays ?? []}
          onChange={(holidays) => set({ holidays })}
          create={newHoliday}
          addLabel={t('worldProfiles.calendar.addHoliday')}
          itemLabel={(i) => t('worldProfiles.item.holiday', { n: i + 1 })}
          renderItem={(holiday, update, i) => (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <Field
                label={t('worldProfiles.calendar.holidayName', { n: i + 1 })}
                value={holiday.name}
                onChange={(name) => update({ ...holiday, name })}
                error={errors[`holidays.${i}.name`]}
                lang={language}
              />
              <SelectField
                label={t('worldProfiles.calendar.holidayMonth', { n: i + 1 })}
                value={String(holiday.month)}
                onChange={(month) => update({ ...holiday, month: Number(month) })}
                options={monthOptions}
                error={errors[`holidays.${i}.month`]}
                lang={language}
              />
              <NumberField
                label={t('worldProfiles.calendar.holidayDay', { n: i + 1 })}
                value={holiday.day}
                onChange={(day) => update({ ...holiday, day: day ?? 1 })}
                error={errors[`holidays.${i}.day`] ?? errors[`holidays.${i}`]}
              />
              <div className="sm:col-span-3">
                <Field
                  label={t('worldProfiles.calendar.holidayDescription', { n: i + 1 })}
                  value={holiday.description ?? ''}
                  onChange={(description) => update({ ...holiday, description })}
                  multiline
                  lang={language}
                />
              </div>
            </div>
          )}
        />
      </Section>
      <Section title={t('worldProfiles.calendar.segments')} hint={t('worldProfiles.calendar.help.segments')} error={errors.segments}>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
          {SEGMENTS.map((segment) => {
            const segments = calendar.segments ?? DEFAULT_SEGMENTS
            return (
              <Field
                key={segment}
                type="time"
                label={t('worldProfiles.calendar.segmentStart', { segment: t(`adventure.segment.${segment}`) })}
                value={clockOf(segments[segment] ?? DEFAULT_SEGMENTS[segment] ?? 0)}
                onChange={(text) => {
                  const minute = minuteOf(text)
                  if (minute !== null) set({ segments: { ...segments, [segment]: minute } })
                }}
                error={errors[`segments.${segment}`]}
              />
            )
          })}
        </div>
      </Section>
    </div>
  )
}

interface SeasonFieldsProps {
  season: Season
  update: (season: Season) => void
  index: number
  months: readonly { value: string; label: string }[]
  errors: Record<string, string>
  language: string
}

function SeasonFields({ season, update, index: i, months, errors, language }: SeasonFieldsProps) {
  const { t } = useTranslation()
  const n = i + 1
  const text = (key: 'description' | 'vegetation' | 'interior', label: string) => (
    <Field
      label={label}
      value={season[key] ?? ''}
      onChange={(value) => update({ ...season, [key]: value })}
      hint={t(`worldProfiles.calendar.help.${key}`)}
      multiline
      lang={language}
    />
  )
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
      <Field
        label={t('worldProfiles.calendar.seasonName', { n })}
        value={season.name}
        onChange={(name) => update({ ...season, name })}
        error={errors[`seasons.${i}.name`]}
        lang={language}
      />
      <SelectField
        label={t('worldProfiles.calendar.seasonStartMonth', { n })}
        value={String(season.start_month)}
        onChange={(month) => update({ ...season, start_month: Number(month) })}
        options={months}
        error={errors[`seasons.${i}.start_month`]}
        lang={language}
      />
      <NumberField
        label={t('worldProfiles.calendar.seasonStartDay', { n })}
        value={season.start_day}
        onChange={(day) => update({ ...season, start_day: day ?? 1 })}
        error={errors[`seasons.${i}.start_day`]}
      />
      <NumberField
        label={t('worldProfiles.calendar.seasonDayLength', { n })}
        value={season.day_length_minutes ?? 0}
        onChange={(minutes) => update({ ...season, day_length_minutes: minutes ?? 0 })}
        error={errors[`seasons.${i}.day_length_minutes`]}
        hint={t('worldProfiles.calendar.help.dayLength')}
      />
      {text('description', t('worldProfiles.calendar.seasonDescription', { n }))}
      {text('vegetation', t('worldProfiles.calendar.seasonVegetation', { n }))}
      {text('interior', t('worldProfiles.calendar.seasonInterior', { n }))}
      <div className="sm:col-span-2">
        <Section title={t('worldProfiles.calendar.lighting', { n })} hint={t('worldProfiles.calendar.help.lighting')}>
          <ListEditor
            items={season.time_descriptions ?? []}
            onChange={(time_descriptions) => update({ ...season, time_descriptions })}
            create={(): Lighting => ({ minute: 0, description: '' })}
            addLabel={t('worldProfiles.calendar.addLighting')}
            itemLabel={(j) => t('worldProfiles.item.lighting', { n: j + 1 })}
            renderItem={(entry, change, j) => (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <Field
                  type="time"
                  label={t('worldProfiles.calendar.lightingFrom', { n: j + 1 })}
                  value={clockOf(entry.minute)}
                  onChange={(value) => {
                    const minute = minuteOf(value)
                    if (minute !== null) change({ ...entry, minute })
                  }}
                />
                <div className="sm:col-span-2">
                  <Field
                    label={t('worldProfiles.calendar.lightingText', { n: j + 1 })}
                    value={entry.description}
                    onChange={(description) => change({ ...entry, description })}
                    error={errors[`seasons.${i}.time_descriptions.${j}.description`]}
                    lang={language}
                  />
                </div>
              </div>
            )}
          />
        </Section>
      </div>
    </div>
  )
}

function Section({ title, hint, error, children }: { title: string; hint?: string; error?: string; children: ReactNode }) {
  return (
    <fieldset className="flex flex-col gap-3">
      <legend className="mb-2 font-ui text-lg font-semibold">{title}</legend>
      {hint && <p className="max-w-prose text-sm text-text-muted">{hint}</p>}
      {error && <p className="text-sm text-status-danger">{error}</p>}
      {children}
    </fieldset>
  )
}
