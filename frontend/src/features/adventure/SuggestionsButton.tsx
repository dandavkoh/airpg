import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useActionSuggestions } from '../../api/queries/adventure'
import { Button } from '../../design/primitives/Button'
import { Dialog } from '../../design/primitives/Dialog'
import { ErrorState } from '../../design/primitives/ErrorState'

interface SuggestionsButtonProps {
  campaignId: string
  language: string
  busy: boolean
  /** Plays the chosen suggestion as the next turn. */
  onPick: (text: string) => void
}

/** FP-015 (legacy `actionSuggestionsModal`): three plausible actions; choosing one plays it. */
export function SuggestionsButton({ campaignId, language, busy, onPick }: SuggestionsButtonProps) {
  const { t } = useTranslation()
  const suggest = useActionSuggestions(campaignId)
  const [open, setOpen] = useState(false)
  const start = () => {
    if (busy) return
    setOpen(true)
    suggest.mutate()
  }
  return (
    <>
      <Button variant="ghost" aria-disabled={busy} onClick={start}>
        {t('adventure.suggestions.open')}
      </Button>
      <Dialog
        open={open}
        onOpenChange={(next) => {
          if (!next) suggest.reset()
          setOpen(next)
        }}
        title={t('adventure.suggestions.title')}
        description={t('adventure.suggestions.description')}
        closeLabel={t('ui.cancel')}
      >
        <p role="status" className="mb-2 font-ui text-sm text-text-muted">
          {suggest.isPending ? t('adventure.suggestions.generating') : ''}
        </p>
        {suggest.isError && <ErrorState error={suggest.error} onRetry={() => suggest.mutate()} />}
        {suggest.data && (
          <ul className="flex flex-col gap-2">
            {suggest.data.actions.map((action) => (
              <li key={action}>
                <button
                  type="button"
                  lang={language}
                  onClick={() => {
                    setOpen(false)
                    onPick(action)
                  }}
                  className="min-h-11 w-full rounded-md border border-border-strong bg-surface-raised p-3 text-left font-narrative hover:border-accent-action"
                >
                  {action}
                </button>
              </li>
            ))}
          </ul>
        )}
      </Dialog>
    </>
  )
}
