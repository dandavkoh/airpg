import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'
import { useGuidance, useRules, useSaveGuidance, useSaveRules, type CampaignRules } from '../../api/queries/rules'
import { Button, buttonClass } from '../../design/primitives/Button'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Field } from '../../design/primitives/Field'
import { Panel } from '../../design/primitives/Panel'
import { Skeleton } from '../../design/primitives/Skeleton'
import { useToast } from '../../design/primitives/useToast'
import { CampaignThemeSelect } from '../../design/theme/CampaignThemeSelect'
import { fieldMessages } from '../../lib/fieldErrors'
import { RuleFields } from './RuleFields'

/**
 * Route `/campaigns/:campaignId/rules` (FP-151, legacy `config.njk` without server and provider settings,
 * which stay in `.env`): display of this campaign, notes for the narrator (FP-025) and its rules (FP-105).
 */
export function RulesPage() {
  const { campaignId = '' } = useParams()
  const { t } = useTranslation()
  const rules = useRules(campaignId)
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-3xl">{t('rules.title')}</h1>
      <Panel heading={t('rules.display')}>
        <div className="flex flex-col gap-2">
          <CampaignThemeSelect />
          <p className="text-sm text-text-muted">
            {t('rules.appSettings')}{' '}
            <Link to="/settings" className={buttonClass('ghost', 'px-1')}>
              {t('nav.settings')}
            </Link>
          </p>
        </div>
      </Panel>
      <GuidanceForm campaignId={campaignId} />
      {rules.isPending && <Skeleton lines={8} />}
      {rules.isError && <ErrorState error={rules.error} onRetry={() => void rules.refetch()} />}
      {rules.data && <RulesForm campaignId={campaignId} initial={rules.data} />}
    </div>
  )
}

function RulesForm({ campaignId, initial }: { campaignId: string; initial: CampaignRules }) {
  const { t } = useTranslation()
  const toast = useToast()
  const save = useSaveRules(campaignId)
  const [draft, setDraft] = useState<Record<string, unknown>>(initial as unknown as Record<string, unknown>)
  const errors = fieldMessages(save.error, t)
  return (
    <form
      aria-label={t('rules.rules')}
      noValidate
      className="flex flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault()
        if (!save.isPending)
          save.mutate(draft as unknown as CampaignRules, { onSuccess: () => toast({ message: t('rules.saved'), tone: 'success' }) })
      }}
    >
      <h2 className="text-2xl">{t('rules.rules')}</h2>
      <p className="max-w-prose text-text-muted">{t('rules.intro')}</p>
      {save.isError && <ErrorState error={save.error} />}
      <RuleFields value={draft} onChange={setDraft} errors={errors} />
      <div>
        <Button type="submit" aria-disabled={save.isPending}>
          {t('rules.save')}
        </Button>
      </div>
    </form>
  )
}

function GuidanceForm({ campaignId }: { campaignId: string }) {
  const { t } = useTranslation()
  const guidance = useGuidance(campaignId)
  const save = useSaveGuidance(campaignId)
  const [draft, setDraft] = useState<string | null>(null)
  const text = draft ?? guidance.data?.text ?? ''
  return (
    <Panel heading={t('rules.guidance.title')}>
      <form
        noValidate
        className="flex flex-col gap-2"
        onSubmit={(event) => {
          event.preventDefault()
          if (!save.isPending) save.mutate(text, { onSuccess: () => setDraft(null) })
        }}
      >
        <Field label={t('rules.guidance.label')} hint={t('rules.guidance.hint')} value={text} onChange={setDraft} multiline />
        {(guidance.isError || save.isError) && <ErrorState error={guidance.error ?? save.error} />}
        <div>
          <Button type="submit" variant="secondary" aria-disabled={save.isPending}>
            {t('rules.guidance.save')}
          </Button>
        </div>
      </form>
    </Panel>
  )
}
