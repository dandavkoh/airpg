import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useCreateWorldProfile, type StartProfile, type WorldProfileEntry } from '../../api/queries/worldProfiles'
import { Button } from '../../design/primitives/Button'
import { Dialog } from '../../design/primitives/Dialog'
import { ErrorState } from '../../design/primitives/ErrorState'
import { useToast } from '../../design/primitives/useToast'
import { themes } from '../../design/theme/registry'
import { ThemePreview } from '../../design/theme/ThemePreview'
import { formatHour, startDateOf, startTimeOf, type StartDate } from '../../lib/calendar'
import { profileIdOf } from '../../lib/ids'
import type { Draft } from './draft'
import { Field } from '../../design/primitives/Field'
import { fieldMessages } from '../../lib/fieldErrors'

const SELECT = 'min-h-11 w-full rounded-md border border-border-strong bg-surface-raised px-3 text-text-primary'
const HOURS = Array.from({ length: 24 }, (_, hour) => hour)

interface SaveProfileDialogProps {
  base: WorldProfileEntry
  draft: Draft
  onSaved: (profileId: string) => void
}

/**
 * Saves the current choices as an own world profile (FP-048): the base profile with a new name, display
 * theme (NF-15, live preview), start date and the character as template. Choosing it again "loads" it.
 */
export function SaveProfileDialog({ base, draft, onSaved }: SaveProfileDialogProps) {
  const { t, i18n } = useTranslation()
  const toast = useToast()
  const save = useCreateWorldProfile()
  const [open, setOpen] = useState(false)
  const [name, setName] = useState('')
  const [theme, setTheme] = useState(base.profile.ui_theme ?? '')
  const [date, setDate] = useState<StartDate>(() => startDateOf(base.calendar, base.start_time))
  const ids = { theme: useId(), month: useId(), day: useId(), hour: useId(), form: useId() }
  const errors = fieldMessages(save.error, t)
  const nameError = errors['profile.name'] ?? errors['profile.id']
  const month = base.calendar.months[date.month]
  const days = Array.from({ length: month?.days ?? 1 }, (_, i) => i + 1)

  const changeOpen = (next: boolean) => {
    if (next) {
      setName('')
      setTheme(base.profile.ui_theme ?? '')
      setDate(startDateOf(base.calendar, base.start_time))
    }
    save.reset()
    setOpen(next)
  }
  const submit = () => {
    const profile: StartProfile = {
      profile: { ...base.profile, id: profileIdOf(name), name, language: draft.language, ui_theme: theme || null },
      calendar: base.calendar,
      start_time: startTimeOf(base.calendar, date),
      character: draft.character,
    }
    save.mutate(profile, {
      onSuccess: (entry) => {
        setOpen(false)
        toast({ message: t('newGame.save.saved', { name: entry.profile.name }), tone: 'success' })
        onSaved(entry.profile.id)
      },
    })
  }

  return (
    <Dialog
      open={open}
      onOpenChange={changeOpen}
      trigger={<Button variant="secondary">{t('newGame.save.open')}</Button>}
      title={t('newGame.save.title')}
      description={t('newGame.save.description', { name: base.profile.name })}
      closeLabel={t('ui.cancel')}
      actions={
        <Button type="submit" form={ids.form} aria-disabled={save.isPending}>
          {t('newGame.save.confirm')}
        </Button>
      }
    >
      <form
        id={ids.form}
        noValidate
        className="flex flex-col gap-4"
        onSubmit={(event) => {
          event.preventDefault()
          event.stopPropagation() // React bubbles through the portal into the step's form
          if (!save.isPending) submit()
        }}
      >
        <Field label={t('newGame.save.name')} value={name} onChange={setName} error={nameError} />
        <div className="flex flex-col gap-1 font-ui">
          <label htmlFor={ids.theme} className="font-semibold">
            {t('ui.theme')}
          </label>
          <select id={ids.theme} value={theme} onChange={(event) => setTheme(event.target.value)} className={SELECT}>
            <option value="">{t('newGame.save.appTheme')}</option>
            {themes.map((option) => (
              <option key={option.id} value={option.id}>
                {t(`themes:${option.id}`)}
              </option>
            ))}
          </select>
        </div>
        <ThemePreview themeId={theme} />
        <fieldset className="grid grid-cols-1 gap-3 font-ui sm:grid-cols-3">
          <legend className="mb-1 font-semibold">{t('newGame.save.start')}</legend>
          <label htmlFor={ids.month} className="sr-only">
            {t('newGame.save.month')}
          </label>
          <select
            id={ids.month}
            value={date.month}
            onChange={(event) => setDate({ ...date, month: Number(event.target.value), day: 1 })}
            className={SELECT}
            lang={base.profile.language}
          >
            {base.calendar.months.map((option, index) => (
              <option key={option.name} value={index}>
                {option.name}
              </option>
            ))}
          </select>
          <label htmlFor={ids.day} className="sr-only">
            {t('newGame.save.day')}
          </label>
          <select id={ids.day} value={date.day} onChange={(event) => setDate({ ...date, day: Number(event.target.value) })} className={SELECT}>
            {days.map((day) => (
              <option key={day} value={day}>
                {day}
              </option>
            ))}
          </select>
          <label htmlFor={ids.hour} className="sr-only">
            {t('newGame.save.hour')}
          </label>
          <select id={ids.hour} value={date.hour} onChange={(event) => setDate({ ...date, hour: Number(event.target.value) })} className={SELECT}>
            {HOURS.map((hour) => (
              <option key={hour} value={hour}>
                {formatHour(hour, i18n.language)}
              </option>
            ))}
          </select>
        </fieldset>
        {save.isError && !nameError && <ErrorState error={save.error} />}
      </form>
    </Dialog>
  )
}
