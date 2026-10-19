import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Button } from '../primitives/Button'

interface ListEditorProps<T> {
  items: readonly T[]
  onChange: (items: T[]) => void
  create: () => T
  /** e.g. "Add month". */
  addLabel: string
  /** Names one entry for its buttons, e.g. "month 2" → "Remove month 2". */
  itemLabel: (index: number) => string
  renderItem: (item: T, update: (item: T) => void, index: number) => ReactNode
}

/** Entries with add, remove and reorder by button; every change is a new list (no drag needed). */
export function ListEditor<T>({ items, onChange, create, addLabel, itemLabel, renderItem }: ListEditorProps<T>) {
  const { t } = useTranslation()
  const replace = (index: number, item: T) => onChange(items.map((old, i) => (i === index ? item : old)))
  const remove = (index: number) => onChange(items.filter((_, i) => i !== index))
  const swap = (index: number, other: number) =>
    onChange(items.map((item, i) => (i === index ? items[other] : i === other ? items[index] : item) as T))
  return (
    <div className="flex flex-col gap-3">
      {items.length > 0 && (
        <ol className="flex flex-col gap-3">
          {items.map((item, index) => (
            // ponytail: index keys; rows hold no local state but number drafts, which end on blur
            <li key={index} className="flex flex-col gap-3 rounded-md border border-border-subtle p-3">
              {renderItem(item, (next) => replace(index, next), index)}
              <div className="flex flex-wrap gap-2">
                <Button variant="ghost" onClick={() => remove(index)}>
                  {t('worldProfiles.list.remove', { item: itemLabel(index) })}
                </Button>
                {index > 0 && (
                  <Button variant="ghost" onClick={() => swap(index, index - 1)}>
                    {t('worldProfiles.list.up', { item: itemLabel(index) })}
                  </Button>
                )}
                {index < items.length - 1 && (
                  <Button variant="ghost" onClick={() => swap(index, index + 1)}>
                    {t('worldProfiles.list.down', { item: itemLabel(index) })}
                  </Button>
                )}
              </div>
            </li>
          ))}
        </ol>
      )}
      <div>
        <Button variant="secondary" onClick={() => onChange([...items, create()])}>
          {addLabel}
        </Button>
      </div>
    </div>
  )
}
