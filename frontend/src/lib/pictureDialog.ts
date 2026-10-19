/**
 * The picture dialog (FP-130–133, lightbox FP-156) opens over any campaign view like the item dialogs:
 * `?picture=<kind>:<id>&pictureName=<name>[&pictureImage=<imageId>]`. The campaign layout shows it.
 */
export const PICTURE_PARAM = 'picture'
export const PICTURE_NAME_PARAM = 'pictureName'
export const PICTURE_IMAGE_PARAM = 'pictureImage'

export const PICTURE_KINDS = ['actor', 'location', 'thing', 'faction', 'exit'] as const
export type PictureKind = (typeof PICTURE_KINDS)[number]

export interface PictureRef {
  kind: PictureKind
  id: string
  name: string
  imageId: string | null
}

export function withPicture(current: URLSearchParams, picture: PictureRef | null): URLSearchParams {
  const next = new URLSearchParams(current)
  for (const key of [PICTURE_PARAM, PICTURE_NAME_PARAM, PICTURE_IMAGE_PARAM]) next.delete(key)
  if (picture) {
    next.set(PICTURE_PARAM, `${picture.kind}:${picture.id}`)
    next.set(PICTURE_NAME_PARAM, picture.name)
    if (picture.imageId) next.set(PICTURE_IMAGE_PARAM, picture.imageId)
  }
  return next
}

export function pictureOf(params: URLSearchParams): PictureRef | null {
  const [kind = '', id = ''] = (params.get(PICTURE_PARAM) ?? '').split(':', 2)
  const known = PICTURE_KINDS.find((k) => k === kind)
  if (!known || !id) return null
  return { kind: known, id, name: params.get(PICTURE_NAME_PARAM) ?? '', imageId: params.get(PICTURE_IMAGE_PARAM) }
}
