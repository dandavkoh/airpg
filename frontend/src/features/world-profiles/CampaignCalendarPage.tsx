import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router'
import { useCalendar, useReplaceCalendar, useScene } from '../../api/queries/adventure'
import type { Calendar } from '../../api/queries/worldProfiles'
import { Button } from '../../design/primitives/Button'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Skeleton } from '../../design/primitives/Skeleton'
import { useToast } from '../../design/primitives/useToast'
import { fieldMessages } from '../../lib/fieldErrors'
import { CalendarEditor } from './CalendarEditor'

/**
 * Route `/campaigns/:campaignId/calendar` (FP-070, legacy PUT /api/calendar): replaces the calendar of a
 * running campaign. The backend keeps every date in place and allows it only in game master mode (403).
 */
export function CampaignCalendarPage() {
  const { campaignId = '' } = useParams()
  const { t } = useTranslation()
  const view = useCalendar(campaignId)
  if (view.isPending) return <Skeleton lines={6} />
  if (view.isError) return <ErrorState error={view.error} onRetry={() => void view.refetch()} />
  return <CalendarForm campaignId={campaignId} initial={view.data.calendar} title={t('campaignCalendar.title')} />
}

function CalendarForm({ campaignId, initial, title }: { campaignId: string; initial: Calendar; title: string }) {
  const { t } = useTranslation()
  const toast = useToast()
  const language = useScene(campaignId).data?.language ?? 'en'
  const replace = useReplaceCalendar(campaignId)
  const [calendar, setCalendar] = useState(initial)
  const errors = fieldMessages(replace.error, t)
  return (
    <form
      noValidate
      className="flex flex-col gap-6"
      onSubmit={(event) => {
        event.preventDefault()
        if (replace.isPending) return
        replace.mutate(calendar, { onSuccess: () => toast({ message: t('campaignCalendar.replaced'), tone: 'success' }) })
      }}
    >
      <div>
        <h1 className="text-3xl">{title}</h1>
        <p className="max-w-prose text-text-muted">{t('campaignCalendar.intro')}</p>
      </div>
      {replace.isError && <ErrorState error={replace.error} />}
      <CalendarEditor calendar={calendar} onChange={setCalendar} errors={errors} language={language} />
      <div>
        <Button type="submit" aria-disabled={replace.isPending}>
          {t('campaignCalendar.replace')}
        </Button>
      </div>
    </form>
  )
}
