import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'
import { useFastTravel, useTravelPreview } from '../../api/queries/map'
import { Button } from '../../design/primitives/Button'
import { Dialog } from '../../design/primitives/Dialog'
import { RefusalError } from '../../design/primitives/RefusalError'
import { Skeleton } from '../../design/primitives/Skeleton'
import { minutes } from '../../lib/numbers'

interface TravelDialogProps {
  campaignId: string
  /** The place to travel to, or null when closed. */
  destination: { id: string; name: string } | null
  nameOf: (id: string) => string
  language: string
  onClose: () => void
}

/** FP-065 (legacy `mapFastTravelConfirmModal`): the backend's route and time first, then the journey. */
export function TravelDialog({ campaignId, destination, nameOf, language, onClose }: TravelDialogProps) {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const preview = useTravelPreview(campaignId, destination?.id ?? null)
  const travel = useFastTravel(campaignId)
  const route = preview.data
  return (
    <Dialog
      open={destination !== null}
      onOpenChange={(next) => {
        if (!next) {
          travel.reset()
          onClose()
        }
      }}
      title={t('map.travel.title', { name: destination?.name ?? '' })}
      closeLabel={t('ui.cancel')}
      actions={
        route && (
          <Button
            aria-disabled={travel.isPending}
            onClick={() =>
              destination &&
              !travel.isPending &&
              travel.mutate(destination.id, { onSuccess: () => void navigate(`/campaigns/${encodeURIComponent(campaignId)}`) })
            }
          >
            {travel.isPending ? t('items.working') : t('map.travel.go')}
          </Button>
        )
      }
    >
      <div className="flex flex-col gap-3 font-ui">
        {preview.isPending && <Skeleton lines={2} />}
        {preview.isError && <RefusalError error={preview.error} prefix="map.refused" />}
        {route && (
          <>
            <p>{t('map.travel.time', { duration: minutes(route.travel_minutes, i18n.language) })}</p>
            <ol aria-label={t('map.travel.route')} className="flex flex-col gap-1">
              {route.steps.map((step) => (
                <li key={step.exit_id} lang={language}>
                  {t('map.travel.step', { from: nameOf(step.from_location_id), to: nameOf(step.to_location_id), duration: minutes(step.travel_minutes, i18n.language) })}
                </li>
              ))}
            </ol>
          </>
        )}
        {travel.isError && <RefusalError error={travel.error} prefix="map.refused" />}
      </div>
    </Dialog>
  )
}
