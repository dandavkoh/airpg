import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useAbandonQuest, usePauseQuest, type Quest } from '../../api/queries/adventure'
import { Button } from '../../design/primitives/Button'
import { Dialog } from '../../design/primitives/Dialog'
import { RefusalError } from '../../design/primitives/RefusalError'
import { QuestEditor } from './QuestEditor'

/** FP-143: pause or resume, edit (game master), abandon after a confirmation. */
export function QuestActions({ campaignId, quest, language }: { campaignId: string; quest: Quest; language: string | undefined }) {
  const { t } = useTranslation()
  const pause = usePauseQuest(campaignId)
  const abandon = useAbandonQuest(campaignId)
  const [confirm, setConfirm] = useState(false)
  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap gap-2">
        <Button
          variant="secondary"
          aria-label={quest.paused ? t('quests.resumeOf', { name: quest.name }) : t('quests.pauseOf', { name: quest.name })}
          onClick={() => !pause.isPending && pause.mutate({ questId: quest.id, paused: !quest.paused })}
        >
          {quest.paused ? t('quests.resume') : t('quests.pause')}
        </Button>
        <QuestEditor campaignId={campaignId} quest={quest} language={language} />
        <Dialog
          open={confirm}
          onOpenChange={(next) => {
            if (!next) abandon.reset()
            setConfirm(next)
          }}
          trigger={
            <Button variant="danger" aria-label={t('quests.abandonOf', { name: quest.name })}>
              {t('quests.abandon')}
            </Button>
          }
          title={t('quests.abandonTitle', { name: quest.name })}
          description={t('quests.abandonDescription')}
          closeLabel={t('ui.cancel')}
          actions={
            <Button variant="danger" disabled={abandon.isPending} onClick={() => abandon.mutate(quest.id, { onSuccess: () => setConfirm(false) })}>
              {t('quests.abandonConfirm')}
            </Button>
          }
        >
          {abandon.isError && <RefusalError error={abandon.error} prefix="quests.refused" />}
        </Dialog>
      </div>
      {pause.isError && <RefusalError error={pause.error} prefix="quests.refused" />}
    </div>
  )
}
