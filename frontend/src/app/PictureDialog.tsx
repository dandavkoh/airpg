import { useId, useState, type ChangeEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router'
import { ApiError } from '../api/client'
import { MAX_UPLOAD_BYTES, UPLOAD_TYPES, useImageJob, useImageStatus, useRequestImage, useUploadImage } from '../api/queries/images'
import { PictureFrame } from '../design/game/Picture'
import { Button } from '../design/primitives/Button'
import { Dialog } from '../design/primitives/Dialog'
import { ErrorState } from '../design/primitives/ErrorState'
import { pictureOf, withPicture, type PictureRef } from '../lib/pictureDialog'

/** FP-130–133, FP-156: the picture dialog over whichever campaign view opened it (`lib/pictureDialog.ts`). */
export function PictureDialog({ campaignId }: { campaignId: string }) {
  const [params, setParams] = useSearchParams()
  const picture = pictureOf(params)
  if (!picture) return null
  return (
    <PictureContent
      key={`${picture.kind}:${picture.id}`}
      campaignId={campaignId}
      picture={picture}
      onShow={(imageId) => setParams((current) => withPicture(current, { ...picture, imageId }), { replace: true })}
      onClose={() => setParams((current) => withPicture(current, null), { replace: true })}
    />
  )
}

interface ContentProps {
  campaignId: string
  picture: PictureRef
  /** A new picture arrived (painted or uploaded): the dialog shows it at once. */
  onShow: (imageId: string) => void
  onClose: () => void
}

/** A file refused before sending, translated like the backend's codes (413, 415). */
const localRefusal = (file: File): ApiError | null => {
  if (file.size > MAX_UPLOAD_BYTES) return new ApiError({ status: 413, code: 'upload_too_large', title: 'Image too large' })
  if (!(UPLOAD_TYPES as readonly string[]).includes(file.type))
    return new ApiError({ status: 415, code: 'unsupported_media', title: 'Unsupported media type' })
  return null
}

function PictureContent({ campaignId, picture, onShow, onClose }: ContentProps) {
  const { t } = useTranslation()
  const fileId = useId()
  const enabled = useImageStatus().data?.enabled ?? false
  const request = useRequestImage(campaignId)
  const upload = useUploadImage(campaignId)
  const [jobId, setJobId] = useState<string | null>(null)
  const job = useImageJob(campaignId, jobId)
  const [refused, setRefused] = useState<ApiError | null>(null)
  const [shownJob, setShownJob] = useState<string | null>(null)
  const done = job.data?.status === 'done' ? job.data.image_id : null
  if (done && shownJob !== job.data?.id) {
    // adjusting state while rendering: the finished job's picture replaces the old one once
    setShownJob(job.data?.id ?? null)
    onShow(done)
  }
  const target = { kind: picture.kind, id: picture.id }
  const running = job.data?.status === 'queued' || job.data?.status === 'running' || request.isPending
  const failed = job.data?.status === 'failed' ? job.data.error : null

  const paint = () => {
    if (running) return
    request.mutate(target, { onSuccess: (started) => setJobId(started.id) })
  }
  const onFile = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = '' // the same file may be chosen again after a refusal
    if (!file) return
    const local = localRefusal(file)
    setRefused(local)
    upload.reset()
    if (!local) upload.mutate({ target, file }, { onSuccess: ({ image_id }) => onShow(image_id) })
  }
  const uploadError = refused ?? (upload.isError ? upload.error : null)

  return (
    <Dialog
      open
      onOpenChange={(open) => !open && onClose()}
      wide
      title={t('pictures.title', { name: picture.name })}
      actions={
        enabled && (
          <Button aria-disabled={running} onClick={paint}>
            {picture.imageId ? t('pictures.repaint') : t('pictures.paint')}
          </Button>
        )
      }
    >
      <div className="flex flex-col gap-4 font-ui">
        <PictureFrame kind={picture.kind} name={picture.name} imageId={picture.imageId} size="large" />
        <div role="status" aria-live="polite" className="text-sm">
          {running && t('pictures.painting', { status: t(`pictures.status.${job.data?.status ?? 'queued'}`) })}
          {upload.isPending && t('pictures.uploading')}
        </div>
        {failed && (
          <ErrorState
            error={new ApiError({ status: 0, code: failed as ApiError['code'], title: t('pictures.failed') })}
            onRetry={enabled ? paint : undefined}
          />
        )}
        {request.isError && <ErrorState error={request.error} />}
        {job.isError && <ErrorState error={job.error} />}
        {!enabled && <p className="text-sm text-text-muted">{t('pictures.disabled')}</p>}
        <div className="flex flex-col gap-1">
          <label htmlFor={fileId} className="font-semibold">
            {t('pictures.upload')}
          </label>
          <p id={`${fileId}-hint`} className="text-sm text-text-muted">
            {t('pictures.uploadHint')}
          </p>
          <input
            id={fileId}
            type="file"
            accept={UPLOAD_TYPES.join(',')}
            aria-describedby={`${fileId}-hint`}
            onChange={onFile}
            className="min-h-11 text-sm file:me-3 file:min-h-11 file:rounded-md file:border file:border-border-strong file:bg-surface-raised file:px-3 file:text-text-primary"
          />
        </div>
        {uploadError && <ErrorState error={uploadError} />}
      </div>
    </Dialog>
  )
}
