import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { useAiHealth, useHealth, type AIHealth, type HealthReport } from '../../api/queries/system'
import { Badge, type BadgeTone } from '../../design/primitives/Badge'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Panel } from '../../design/primitives/Panel'
import { Skeleton } from '../../design/primitives/Skeleton'

const AI_TONE: Record<AIHealth['status'], BadgeTone> = { configured: 'success', unconfigured: 'warning', misconfigured: 'danger' }

/** Replaces the legacy debug page (FP-152): version, data folder and AI status, never secrets. */
export function DiagnosticsPage() {
  const { t } = useTranslation()
  return (
    <>
      <h1 className="mb-2 text-3xl">{t('diagnostics.title')}</h1>
      <p className="mb-6 max-w-prose text-text-muted">{t('diagnostics.intro')}</p>
      <div className="grid gap-6 md:grid-cols-2">
        <Panel heading={t('diagnostics.backend')}>
          <BackendStatus />
        </Panel>
        <Panel heading={t('diagnostics.ai')}>
          <AiStatus />
        </Panel>
      </div>
    </>
  )
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 py-2">
      <dt className="text-text-muted">{label}</dt>
      <dd className="font-ui">{children}</dd>
    </div>
  )
}

function BackendStatus() {
  const { t } = useTranslation()
  const health = useHealth()
  if (health.isPending) return <Skeleton lines={3} />
  if (health.isError) return <ErrorState error={health.error} onRetry={() => void health.refetch()} />
  const report: HealthReport = health.data
  return (
    <dl className="divide-y divide-border-subtle">
      <Row label={t('diagnostics.status')}>
        <Badge tone={report.status === 'ok' ? 'success' : 'warning'}>{t(`diagnostics.health.${report.status}`)}</Badge>
      </Row>
      <Row label={t('diagnostics.version')}>{report.version}</Row>
      <Row label={t('diagnostics.dataDir')}>
        <Badge tone={report.data_dir_writable ? 'success' : 'danger'}>
          {report.data_dir_writable ? t('diagnostics.writable') : t('diagnostics.notWritable')}
        </Badge>
      </Row>
    </dl>
  )
}

function AiStatus() {
  const { t } = useTranslation()
  const ai = useAiHealth()
  if (ai.isPending) return <Skeleton lines={3} />
  if (ai.isError) return <ErrorState error={ai.error} onRetry={() => void ai.refetch()} />
  const { status, providers, routes, errors } = ai.data
  const routeEntries = Object.entries(routes)
  return (
    <div className="flex flex-col gap-4">
      <dl className="divide-y divide-border-subtle">
        <Row label={t('diagnostics.status')}>
          <Badge tone={AI_TONE[status]}>{t(`diagnostics.aiStatus.${status}`)}</Badge>
        </Row>
      </dl>
      <section>
        <h3 className="mb-1 font-semibold">{t('diagnostics.providers')}</h3>
        {providers.length === 0 ? (
          <p className="text-text-muted">{t('diagnostics.noProviders')}</p>
        ) : (
          <ul className="font-ui">
            {providers.map((provider) => (
              <li key={provider.name}>
                {provider.name} <span className="text-text-muted">· {provider.model}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
      {routeEntries.length > 0 && (
        <section>
          <h3 className="mb-1 font-semibold">{t('diagnostics.routes')}</h3>
          <dl className="divide-y divide-border-subtle">
            {routeEntries.map(([purpose, provider]) => (
              <Row key={purpose} label={purpose}>
                {provider ?? t('diagnostics.defaultRoute')}
              </Row>
            ))}
          </dl>
        </section>
      )}
      {errors.length > 0 && (
        <section>
          <h3 className="mb-1 font-semibold text-status-danger">{t('diagnostics.errors')}</h3>
          <ul className="list-disc pl-5 font-ui text-sm">
            {errors.map((error) => (
              <li key={error}>{error}</li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}
