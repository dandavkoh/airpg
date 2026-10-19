import { useTranslation } from 'react-i18next'
import { Button } from '../../design/primitives/Button'
import type { CommandOutput } from './useSlashCommand'

/** FP-160: what a slash command answered, above the action field until closed. */
export function CommandResult({ output, onClose }: { output: CommandOutput; onClose: () => void }) {
  const { t } = useTranslation()
  const error = output.tone === 'error'
  return (
    <section
      role={error ? 'alert' : 'status'}
      aria-label={t('slash.result', { command: output.title })}
      className={`flex flex-col gap-1 rounded-lg border bg-surface-sunken p-3 font-ui text-sm ${error ? 'border-status-danger' : 'border-border-subtle'}`}
    >
      <div className="flex items-center justify-between gap-2">
        <code className={error ? 'text-status-danger' : 'font-semibold'}>{output.title}</code>
        <Button variant="ghost" aria-label={t('slash.closeResult')} onClick={onClose}>
          <span aria-hidden="true">×</span>
        </Button>
      </div>
      <ul className="flex max-h-48 flex-col gap-1 overflow-y-auto">
        {output.lines.map((line, index) => (
          <li key={index}>{line}</li>
        ))}
      </ul>
    </section>
  )
}
