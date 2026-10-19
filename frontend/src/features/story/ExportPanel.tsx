import { useTranslation } from 'react-i18next'
import { exportUrl, type ExportFormat } from '../../api/queries/story'
import { buttonClass } from '../../design/primitives/Button'
import { Panel } from '../../design/primitives/Panel'

const FORMATS: { format: ExportFormat; extension: string }[] = [
  { format: 'markdown', extension: 'md' },
  { format: 'json', extension: 'json' },
]

/** FP-166 (legacy `/export_history`, `/scene_summaries`): the story as Markdown or JSON, saved by the browser. */
export function ExportPanel({ campaignId }: { campaignId: string }) {
  const { t } = useTranslation()
  return (
    <Panel heading={t('story.export.title')}>
      <p className="mb-3 text-text-muted">{t('story.export.hint')}</p>
      <div className="flex flex-wrap gap-2">
        {FORMATS.map(({ format, extension }) => (
          <a key={format} href={exportUrl(campaignId, format)} download={`${campaignId}.${extension}`} className={buttonClass('secondary')}>
            {t(`story.export.${format}`)}
          </a>
        ))}
      </div>
    </Panel>
  )
}
