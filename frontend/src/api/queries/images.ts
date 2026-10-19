import { useMutation, useQuery } from '@tanstack/react-query'
import { useEffect } from 'react'
import { API_BASE, apiRequest } from '../client'
import type { components } from '../schema'
import { useInvalidateCampaignState } from './adventure'

type Schemas = components['schemas']
export type ImageTarget = Schemas['ImageTarget']
export type ImageKind = ImageTarget['kind']
export type ImageJob = Schemas['ImageJob']

/** The backend refuses more (413); checked before sending only to answer at once. */
export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024
export const UPLOAD_TYPES = ['image/png', 'image/jpeg', 'image/webp', 'image/gif'] as const
/** FP-133: how often a running job is asked for its state. */
export const JOB_POLL_MS = 1500

const path = (id: string) => `/campaigns/${encodeURIComponent(id)}`

export const imageUrl = (imageId: string) => `${API_BASE}/images/${encodeURIComponent(imageId)}`

/** FP-130: false without an image provider; requests then answer 503 `images_disabled`. Uploads still work. */
export const useImageStatus = () =>
  useQuery({
    queryKey: ['system', 'images'] as const,
    queryFn: ({ signal }) => apiRequest<Schemas['ImageStatus']>('/images/status', { signal }),
  })

/** FP-130: the AI writes the prompt, the image provider paints; the job is followed with `useImageJob`. */
export function useRequestImage(id: string) {
  return useMutation({
    mutationFn: (target: ImageTarget) => apiRequest<ImageJob>(`${path(id)}/images/requests`, { method: 'POST', body: target }),
  })
}

const running = (job: ImageJob | undefined) => job?.status === 'queued' || job?.status === 'running'

/** FP-133: polls while the job runs; once it is done, the campaign's views load the new picture. */
export function useImageJob(id: string, jobId: string | null) {
  const invalidate = useInvalidateCampaignState(id)
  const job = useQuery({
    queryKey: ['campaigns', id, 'images', 'jobs', jobId] as const,
    queryFn: ({ signal }) => apiRequest<ImageJob>(`${path(id)}/images/jobs/${encodeURIComponent(jobId ?? '')}`, { signal }),
    enabled: jobId !== null,
    // a failed GET (e.g. 404) stops polling; the dialog shows the error
    refetchInterval: (query) => (query.state.status !== 'error' && (running(query.state.data) || !query.state.data) ? JOB_POLL_MS : false),
  })
  const done = job.data?.status === 'done'
  useEffect(() => {
    if (done) void invalidate()
  }, [done, invalidate])
  return job
}

/** FP-131: the raw file goes up; its bytes decide the type on the server (413, 415, 422). */
export function useUploadImage(id: string) {
  const invalidate = useInvalidateCampaignState(id)
  return useMutation({
    mutationFn: ({ target, file }: { target: ImageTarget; file: Blob }) =>
      apiRequest<Schemas['Uploaded']>(
        `${path(id)}/images/upload?kind=${encodeURIComponent(target.kind)}&id=${encodeURIComponent(target.id)}`,
        { method: 'POST', body: file },
      ),
    onSuccess: () => invalidate(),
  })
}
