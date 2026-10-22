import { useId, useState, type ReactNode } from 'react'
import { Trans, useTranslation } from 'react-i18next'
import { ApiError } from '../../api/client'
import { DiceReveal } from '../effects/DiceReveal'
import type { RolledCheck } from '../effects/DicePlaque'
import { DiceRoll } from '../effects/DiceRoll'
import { Highlight } from '../effects/Highlight'
import { TextReveal } from '../effects/TextReveal'
import { Badge } from '../primitives/Badge'
import { Button } from '../primitives/Button'
import { Dialog } from '../primitives/Dialog'
import { EmptyState } from '../primitives/EmptyState'
import { ErrorState } from '../primitives/ErrorState'
import { InlineFieldError } from '../primitives/InlineFieldError'
import { Meter } from '../primitives/Meter'
import { OutcomeBadge, type Degree } from '../primitives/OutcomeBadge'
import { Panel } from '../primitives/Panel'
import { Popover } from '../primitives/Popover'
import { Skeleton } from '../primitives/Skeleton'
import { Tabs } from '../primitives/Tabs'
import { Tooltip } from '../primitives/Tooltip'
import { useToast } from '../primitives/useToast'
import { ThemeSwitcher } from '../theme/ThemeSwitcher'

const DEGREES: readonly Degree[] = [
  'critical_success',
  'major_success',
  'success',
  'barely_succeeded',
  'barely_failed',
  'failure',
  'major_failure',
  'critical_failure',
]

/** Each replay throws the next of these, so every landing (critical, success, partial, failure) can be seen. */
const DEMO_GRADES = [
  { degree: 'barely_succeeded', total: 16 },
  { degree: 'success', total: 19 },
  { degree: 'major_success', total: 26 },
  { degree: 'critical_success', total: 36, die_at_least: 16 },
] as const
const demoCheck = (label: string, die: number, circumstance: number) => ({
  label,
  dc: 16,
  skill: 4,
  attribute_bonus: 2,
  circumstance,
  total: die + 6 + circumstance, // demo data only; real totals come from the backend
  grades: [...DEMO_GRADES],
})
const DEMO_ROLLS: readonly { die: number; degree: Degree; check: RolledCheck }[] = [
  { die: 20, degree: 'major_success', check: demoCheck('Perception', 20, 2) },
  { die: 11, degree: 'success', check: demoCheck('Athletics', 11, 3) },
  { die: 9, degree: 'barely_failed', check: demoCheck('Stealth', 9, -1) },
  { die: 6, degree: 'failure', check: { label: 'Persuasion', opponent_total: 18, skill: 3, attribute_bonus: 1, circumstance: 0, total: 10 } },
  { die: 1, degree: 'critical_failure', check: { ...demoCheck('Arcana', 1, -5), dc: 26, grades: [] } },
]

const DEMO_ERROR = new ApiError({ status: 503, code: 'ai_unavailable', title: 'AI unavailable', requestId: 'req-demo-42' })

/** Dev-only showcase (route `/_design`): every primitive in every state, in the active theme. */
export function DesignPage() {
  const { t } = useTranslation()
  const toast = useToast()
  const fieldId = useId()
  const [replay, setReplay] = useState(0)
  const [demoDismissed, setDemoDismissed] = useState(0)
  const demoRoll = replay > demoDismissed ? DEMO_ROLLS[(replay - 1) % DEMO_ROLLS.length] : undefined

  return (
    <div className="mx-auto flex max-w-5xl flex-col gap-10 px-4 py-8">
      <header className="flex flex-wrap items-end justify-between gap-4 border-b border-border-subtle pb-6">
        <div>
          <h1 className="text-4xl">{t('design.title')}</h1>
          <p className="mt-2 text-text-muted">{t('design.intro')}</p>
        </div>
        <ThemeSwitcher />
      </header>

      <Section title={t('design.effects')}>
        <Panel variant="reading" as="article" heading={t('design.reading')}>
          <TextReveal key={replay}>
            <Trans i18nKey="design.narration" components={{ hl: <Highlight /> }} />
          </TextReveal>
        </Panel>
        <p className="flex items-center gap-3 font-ui">
          {t('design.die')}
          <DiceReveal key={replay} className="font-display text-4xl text-accent-action">
            17
          </DiceReveal>
        </p>
        {demoRoll && <DiceRoll key={replay} {...demoRoll} onDismiss={() => setDemoDismissed(replay)} />}
        <Button variant="ghost" onClick={() => setReplay((count) => count + 1)}>
          {t('design.replay')}
        </Button>
      </Section>

      <Section title={t('design.buttons')}>
        <div className="flex flex-wrap gap-3">
          <Button>{t('design.primary')}</Button>
          <Button variant="secondary">{t('design.secondary')}</Button>
          <Button variant="ghost">{t('design.ghost')}</Button>
          <Button variant="danger">{t('design.danger')}</Button>
          <Button disabled>{t('design.disabled')}</Button>
        </div>
      </Section>

      <Section title={t('design.panels')}>
        <div className="grid gap-4 md:grid-cols-2">
          <Panel heading={t('design.raised')}>
            <p>{t('design.raisedBody')}</p>
          </Panel>
          <Panel variant="sunken">
            <p>{t('design.sunken')}</p>
          </Panel>
        </div>
      </Section>

      <Section title={t('design.overlays')}>
        <div className="flex flex-wrap items-center gap-3">
          <Dialog trigger={<Button>{t('design.openDialog')}</Button>} title={t('design.dialogTitle')}>
            <p>{t('design.dialogBody')}</p>
          </Dialog>
          <Tooltip content={t('design.tooltip')}>
            <Button variant="secondary">{t('design.tooltipTrigger')}</Button>
          </Tooltip>
          <Popover trigger={<Button variant="secondary">{t('design.popoverTrigger')}</Button>} label={t('design.popoverLabel')}>
            <p>{t('design.popoverBody')}</p>
          </Popover>
        </div>
        <Tabs
          label={t('design.tabsLabel')}
          items={[
            { value: 'stats', label: t('design.tabStats'), content: <p>{t('design.tabStatsBody')}</p> },
            { value: 'gear', label: t('design.tabGear'), content: <p>{t('design.tabGearBody')}</p> },
            { value: 'notes', label: t('design.tabNotes'), content: <p>{t('design.tabNotesBody')}</p> },
          ]}
        />
      </Section>

      <Section title={t('design.feedback')}>
        <div className="flex flex-wrap gap-2">
          <Badge>{t('design.badgeNeutral')}</Badge>
          <Badge tone="success" icon="✓">
            {t('design.badgeSuccess')}
          </Badge>
          <Badge tone="danger" icon="✚">
            {t('design.badgeDanger')}
          </Badge>
          <Badge tone="warning" icon="!">
            {t('design.badgeWarning')}
          </Badge>
          <Badge tone="info" icon="i">
            {t('design.badgeInfo')}
          </Badge>
          <Badge tone="ai" icon="✧">
            {t('design.badgeAi')}
          </Badge>
        </div>
        <div className="flex flex-wrap gap-2">
          {DEGREES.map((degree) => (
            <OutcomeBadge key={degree} degree={degree} />
          ))}
        </div>
        <div>
          <Button variant="secondary" onClick={() => toast({ message: t('design.toastMessage'), tone: 'success' })}>
            {t('design.showToast')}
          </Button>
        </div>
      </Section>

      <Section title={t('design.meters')}>
        <div className="grid max-w-md gap-4">
          <Meter label={t('design.hp')} value={12} max={20} valueText={t('design.hpValue', { value: 12, max: 20 })} tone="danger" />
          <Meter label={t('design.hunger')} value={65} max={100} valueText={t('design.hungerValue')} tone="warning" />
          <Meter label={t('design.mana')} value={7} max={10} valueText={t('design.hpValue', { value: 7, max: 10 })} tone="ai" />
        </div>
      </Section>

      <Section title={t('design.states')}>
        <div className="grid gap-4 md:grid-cols-2">
          <Panel>
            <Skeleton lines={4} />
          </Panel>
          <ErrorState error={DEMO_ERROR} onRetry={() => setReplay((count) => count + 1)} />
        </div>
        <EmptyState
          title={t('design.emptyTitle')}
          description={t('design.emptyDescription')}
          action={<Button>{t('design.emptyAction')}</Button>}
        />
      </Section>

      <Section title={t('design.form')}>
        <div className="max-w-sm font-ui">
          <label htmlFor={`${fieldId}-input`} className="mb-1 block">
            {t('design.fieldLabel')}
          </label>
          <input
            id={`${fieldId}-input`}
            defaultValue="A"
            aria-invalid="true"
            aria-describedby={fieldId}
            className="min-h-11 w-full rounded-md border border-status-danger bg-surface-sunken px-3 text-text-primary"
          />
          <InlineFieldError id={fieldId} messages={[t('design.fieldError')]} />
        </div>
      </Section>
    </div>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-4">
      <h2 className="text-2xl text-text-primary">{title}</h2>
      {children}
    </section>
  )
}
