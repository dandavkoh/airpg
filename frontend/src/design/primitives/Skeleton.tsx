import { useTranslation } from 'react-i18next'

const LINE_WIDTHS = ['w-full', 'w-11/12', 'w-4/5', 'w-2/3']

/** Loading placeholder in the shape of text lines; pulses by opacity only. */
export function Skeleton({ lines = 3 }: { lines?: number }) {
  const { t } = useTranslation()
  return (
    <div role="status" className="flex flex-col gap-2">
      <span className="sr-only">{t('ui.loading')}</span>
      {Array.from({ length: lines }, (_, index) => (
        <div
          key={index}
          aria-hidden="true"
          className={`h-4 animate-pulse rounded-sm bg-surface-sunken ${LINE_WIDTHS[index % LINE_WIDTHS.length]}`}
        />
      ))}
    </div>
  )
}
