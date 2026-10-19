import { useId, useState, type ChangeEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router'
import {
  useDeleteLorebook,
  useImportLorebook,
  useLorebook,
  useLorebooks,
  useSetLorebookEnabled,
  type LorebookSummary,
} from '../../api/queries/story'
import { Badge } from '../../design/primitives/Badge'
import { Button } from '../../design/primitives/Button'
import { Dialog } from '../../design/primitives/Dialog'
import { EmptyState } from '../../design/primitives/EmptyState'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Panel } from '../../design/primitives/Panel'
import { Skeleton } from '../../design/primitives/Skeleton'
import { whole } from '../../lib/numbers'

/** Route `/campaigns/:campaignId/lorebooks` (FP-154, FP-075, legacy `lorebooks.njk`): import, switch, read, remove. */
export function LorebooksPage() {
  const { campaignId = '' } = useParams()
  const { t } = useTranslation()
  const books = useLorebooks(campaignId)
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-3xl">{t('lorebooks.title')}</h1>
      <p className="max-w-prose text-text-muted">{t('lorebooks.intro')}</p>
      <ImportForm campaignId={campaignId} />
      {books.isPending && <Skeleton lines={4} />}
      {books.isError && <ErrorState error={books.error} onRetry={() => void books.refetch()} />}
      {books.data &&
        (books.data.length === 0 ? (
          <EmptyState title={t('lorebooks.none')} description={t('lorebooks.noneHint')} />
        ) : (
          <ul aria-label={t('lorebooks.title')} className="flex flex-col gap-3">
            {books.data.map((book) => (
              <Book key={book.id} campaignId={campaignId} book={book} />
            ))}
          </ul>
        ))}
    </div>
  )
}

function ImportForm({ campaignId }: { campaignId: string }) {
  const { t } = useTranslation()
  const id = useId()
  const add = useImportLorebook(campaignId)
  const [notJson, setNotJson] = useState(false)
  const onFile = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    setNotJson(false)
    add.reset()
    try {
      const data: unknown = JSON.parse(await file.text())
      if (typeof data !== 'object' || data === null || Array.isArray(data)) throw new TypeError('not a lorebook object')
      add.mutate({ name: file.name.replace(/\.json$/i, ''), data: data as Record<string, unknown>, enabled: true })
    } catch {
      setNotJson(true)
    }
  }
  return (
    <Panel heading={t('lorebooks.import')}>
      <div className="flex flex-col gap-2 font-ui">
        <label htmlFor={id} className="font-semibold">
          {t('lorebooks.file')}
        </label>
        <p id={`${id}-hint`} className="text-sm text-text-muted">
          {t('lorebooks.fileHint')}
        </p>
        <input
          id={id}
          type="file"
          accept="application/json,.json"
          aria-describedby={`${id}-hint`}
          onChange={(event) => void onFile(event)}
          className="min-h-11 text-sm file:me-3 file:min-h-11 file:rounded-md file:border file:border-border-strong file:bg-surface-raised file:px-3 file:text-text-primary"
        />
        {add.isPending && <p role="status">{t('lorebooks.importing')}</p>}
        {add.isSuccess && <p role="status">{t('lorebooks.imported', { name: add.data.name, count: add.data.entries })}</p>}
        {notJson && (
          <p role="alert" className="text-status-danger">
            {t('lorebooks.notJson')}
          </p>
        )}
        {add.isError && <ErrorState error={add.error} />}
      </div>
    </Panel>
  )
}

function Book({ campaignId, book }: { campaignId: string; book: LorebookSummary }) {
  const { t, i18n } = useTranslation()
  const toggle = useSetLorebookEnabled(campaignId)
  const remove = useDeleteLorebook(campaignId)
  const [removing, setRemoving] = useState(false)
  const labelId = useId()
  return (
    <li aria-labelledby={labelId} className="flex flex-col gap-2 rounded-md border border-border-subtle p-3 font-ui">
      <div className="flex flex-wrap items-center gap-2">
        <span id={labelId} className="font-semibold">
          {book.name}
        </span>
        <Badge tone={book.enabled ? 'success' : 'neutral'}>{book.enabled ? t('lorebooks.on') : t('lorebooks.off')}</Badge>
        <span className="text-sm text-text-muted">
          {t('lorebooks.size', { count: book.entries, tokens: whole(book.tokens, i18n.language) })}
        </span>
      </div>
      <div className="flex flex-wrap gap-2">
        <label className="flex min-h-11 items-center gap-2">
          <input
            type="checkbox"
            className="size-5"
            checked={book.enabled}
            onChange={(event) => !toggle.isPending && toggle.mutate({ lorebookId: book.id, enabled: event.target.checked })}
          />
          {t('lorebooks.use', { name: book.name })}
        </label>
        <Entries campaignId={campaignId} book={book} />
        <Dialog
          open={removing}
          onOpenChange={setRemoving}
          title={t('lorebooks.removeTitle', { name: book.name })}
          description={t('lorebooks.removeHint')}
          closeLabel={t('ui.cancel')}
          trigger={
            <Button variant="ghost" aria-label={t('lorebooks.removeOf', { name: book.name })}>
              {t('lorebooks.remove')}
            </Button>
          }
          actions={
            <Button variant="danger" aria-disabled={remove.isPending} onClick={() => !remove.isPending && remove.mutate(book.id, { onSuccess: () => setRemoving(false) })}>
              {t('lorebooks.remove')}
            </Button>
          }
        >
          {remove.isError && <ErrorState error={remove.error} />}
        </Dialog>
      </div>
      {toggle.isError && <ErrorState error={toggle.error} />}
    </li>
  )
}

function Entries({ campaignId, book }: { campaignId: string; book: LorebookSummary }) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const full = useLorebook(campaignId, open ? book.id : null)
  return (
    <Dialog
      wide
      open={open}
      onOpenChange={setOpen}
      title={book.name}
      trigger={
        <Button variant="secondary" aria-label={t('lorebooks.readOf', { name: book.name })}>
          {t('lorebooks.read')}
        </Button>
      }
    >
      {full.isPending && <Skeleton lines={4} />}
      {full.isError && <ErrorState error={full.error} />}
      {full.data && (
        <ul className="flex flex-col gap-3 font-ui">
          {(full.data.entries ?? []).map((entry) => (
            <li key={entry.uid} className="rounded-md border border-border-subtle p-3">
              <p className="text-sm text-text-muted">
                {t('lorebooks.keys', { keys: (entry.keys ?? []).join(', ') })}
                {entry.constant && ` · ${t('lorebooks.constant')}`}
                {entry.enabled === false && ` · ${t('lorebooks.off')}`}
              </p>
              <p className="whitespace-pre-line font-narrative">{entry.content}</p>
            </li>
          ))}
        </ul>
      )}
    </Dialog>
  )
}
