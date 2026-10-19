import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import type { components } from '../../api/schema'
import { Button } from '../../design/primitives/Button'
import { Popover } from '../../design/primitives/Popover'
import { signed } from '../../lib/numbers'

type ValueLine = components['schemas']['ValueLine'] & { bonus?: number }

interface ValueTableProps {
  caption: string
  lines: ValueLine[]
  /** Extra cell per row, e.g. the button that raises a skill. */
  action?: (line: ValueLine) => ReactNode
}

/** FP-031: effective values from the backend; the breakdown names every modifier and its source. */
export function ValueTable({ caption, lines, action }: ValueTableProps) {
  const { t, i18n } = useTranslation()
  const hasBonus = lines.some((line) => line.bonus !== undefined)
  return (
    <table className="w-full border-collapse font-ui">
      <caption className="sr-only">{caption}</caption>
      <thead className="sr-only">
        <tr>
          <th scope="col">{t('character.table.name')}</th>
          <th scope="col">{t('character.table.value')}</th>
          {hasBonus && <th scope="col">{t('character.table.bonus')}</th>}
          <th scope="col">{t('character.table.details')}</th>
        </tr>
      </thead>
      <tbody>
        {lines.map((line) => (
          <tr key={line.id} className="border-b border-border-subtle last:border-0">
            <th scope="row" className="py-1 pr-2 text-left font-normal">
              {line.label}
            </th>
            <td className="px-2 text-right text-lg font-semibold">{line.value}</td>
            {hasBonus && (
              <td className="px-2 text-right text-text-muted">
                {line.bonus !== undefined && signed(line.bonus, i18n.language)}
              </td>
            )}
            <td className="py-1 pl-2">
              <div className="flex justify-end gap-1">
                {line.modifiers.length > 0 && <Breakdown line={line} />}
                {action?.(line)}
              </div>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function Breakdown({ line }: { line: ValueLine }) {
  const { t, i18n } = useTranslation()
  const label = t('character.breakdown', { name: line.label })
  return (
    <Popover
      label={label}
      trigger={
        <Button variant="ghost" aria-label={label} className="px-2">
          <span aria-hidden="true">±</span>
        </Button>
      }
    >
      <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 font-ui text-sm">
        <dt>{t('character.base')}</dt>
        <dd className="text-right">{line.base}</dd>
        {line.modifiers.map((modifier, index) => (
          // ponytail: index key; the list is rebuilt whole on every sheet refresh, never reordered in place
          <ModifierRow key={index} label={modifier.origin || t(`character.source.${modifier.source}`)}>
            <span className="text-text-muted">{t(`character.source.${modifier.source}`)}</span>{' '}
            {signed(modifier.amount, i18n.language)}
          </ModifierRow>
        ))}
        <dt className="border-t border-border-subtle pt-1 font-semibold">{t('character.total')}</dt>
        <dd className="border-t border-border-subtle pt-1 text-right font-semibold">{line.value}</dd>
      </dl>
    </Popover>
  )
}

function ModifierRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <>
      <dt>{label}</dt>
      <dd className="text-right">{children}</dd>
    </>
  )
}
