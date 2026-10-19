import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router'
import { imageUrl } from '../../api/queries/images'
import { withPicture, type PictureKind } from '../../lib/pictureDialog'

const GLYPHS: Record<PictureKind, string> = { actor: '☺', location: '⌂', thing: '◆', faction: '⚑', exit: '⇥' }
const SIZES = { icon: 'size-11 text-lg', thumb: 'size-16 text-2xl', portrait: 'size-40 text-5xl', large: 'max-h-96 w-full text-7xl' } as const

interface PictureFrameProps {
  kind: PictureKind
  name: string
  imageId: string | null | undefined
  size: keyof typeof SIZES
}

/** A picture, or a designed placeholder in the theme's colours where none exists yet (FP-130). */
export function PictureFrame({ kind, name, imageId, size }: PictureFrameProps) {
  const { t } = useTranslation()
  if (imageId) {
    return <img src={imageUrl(imageId)} alt={t('pictures.alt', { name })} className={`${SIZES[size]} rounded-md object-cover`} />
  }
  return (
    <span
      role="img"
      aria-label={t('pictures.none', { name })}
      className={`${SIZES[size]} ${size === 'large' ? 'aspect-square' : ''} flex items-center justify-center rounded-md border-2 border-dashed border-border-strong bg-surface-sunken font-display text-text-muted`}
    >
      {/* a glyph only: text here would not match the button's name (axe label-content-name-mismatch) */}
      <span aria-hidden="true">{GLYPHS[kind]}</span>
    </span>
  )
}

interface PictureProps extends Omit<PictureFrameProps, 'size'> {
  id: string
  size?: 'icon' | 'thumb' | 'portrait'
}

/** The picture as a button: it opens the picture dialog (lightbox, request, upload) over the current view. */
export function Picture({ kind, id, name, imageId, size = 'thumb' }: PictureProps) {
  const { t } = useTranslation()
  const [, setParams] = useSearchParams()
  return (
    <button
      type="button"
      aria-label={t('pictures.open', { name })}
      onClick={() => setParams((current) => withPicture(current, { kind, id, name, imageId: imageId ?? null }))}
      className="shrink-0 rounded-md"
    >
      <PictureFrame kind={kind} name={name} imageId={imageId} size={size} />
    </button>
  )
}
