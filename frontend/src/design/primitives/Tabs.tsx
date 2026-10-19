import * as RadixTabs from '@radix-ui/react-tabs'
import type { ReactNode } from 'react'

export interface TabItem {
  value: string
  label: ReactNode
  content: ReactNode
}

interface TabsProps {
  /** Accessible name of the tab list. */
  label: string
  items: readonly TabItem[]
  defaultValue?: string
  /** Controlled use, e.g. switching tabs from inside a panel. */
  value?: string
  onValueChange?: (value: string) => void
}

/** Tabs on Radix: arrow keys move between tabs, Tab moves into the panel. */
export function Tabs({ label, items, defaultValue = items[0]?.value, value, onValueChange }: TabsProps) {
  return (
    <RadixTabs.Root defaultValue={defaultValue} value={value} onValueChange={onValueChange}>
      <RadixTabs.List aria-label={label} className="flex flex-wrap gap-1 border-b border-border-subtle">
        {items.map((item) => (
          <RadixTabs.Trigger
            key={item.value}
            value={item.value}
            className="-mb-px min-h-11 border-b-2 border-transparent px-4 font-ui text-text-muted transition-colors duration-(--motion-fast) hover:text-text-primary data-[state=active]:border-accent-action data-[state=active]:text-text-primary"
          >
            {item.label}
          </RadixTabs.Trigger>
        ))}
      </RadixTabs.List>
      {items.map((item) => (
        <RadixTabs.Content key={item.value} value={item.value} className="pt-4">
          {item.content}
        </RadixTabs.Content>
      ))}
    </RadixTabs.Root>
  )
}
