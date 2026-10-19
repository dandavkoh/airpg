import { useTranslation } from 'react-i18next'
import { useParams, useSearchParams } from 'react-router'
import { useScene } from '../../api/queries/adventure'
import { useGameMaster } from '../../api/queries/rules'
import { Tabs } from '../../design/primitives/Tabs'
import { ExportPanel } from './ExportPanel'
import { Mysteries, PlotNotes } from './Secrets'
import { ScheduledEvents, SceneSummaries, StoryEntries } from './StoryLists'

/**
 * Route `/campaigns/:campaignId/story` (FP-147, legacy "Story Tools" tab): the story searchable, scene
 * summaries, scheduled events and the export; mysteries and plot notes only in game master mode (the
 * backend refuses them otherwise, 403). `?tab=` opens a section (slash commands use it).
 */
export function StoryToolsPage() {
  const { campaignId = '' } = useParams()
  const { t } = useTranslation()
  const [params, setParams] = useSearchParams()
  const gameMaster = useGameMaster(campaignId)
  const language = useScene(campaignId).data?.language ?? 'en'
  const props = { campaignId, language }
  const items = [
    { value: 'entries', label: t('story.entries'), content: <StoryEntries {...props} /> },
    { value: 'scenes', label: t('story.scenes'), content: <SceneSummaries {...props} /> },
    { value: 'scheduled', label: t('story.scheduled'), content: <ScheduledEvents {...props} /> },
    ...(gameMaster
      ? [
          { value: 'mysteries', label: t('story.mysteries'), content: <Mysteries {...props} /> },
          { value: 'plot', label: t('story.plot'), content: <PlotNotes {...props} /> },
        ]
      : []),
  ]
  const asked = params.get('tab')
  const tab = items.some((item) => item.value === asked) ? (asked ?? 'entries') : 'entries'
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-3xl">{t('story.title')}</h1>
      <p className="max-w-prose text-text-muted">{gameMaster ? t('story.introGm') : t('story.intro')}</p>
      <Tabs label={t('story.sections')} items={items} value={tab} onValueChange={(value) => setParams({ tab: value }, { replace: true })} />
      <ExportPanel campaignId={campaignId} />
    </div>
  )
}
