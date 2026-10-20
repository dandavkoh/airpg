import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Button } from '../primitives/Button'

export interface GraphNode {
  id: string
  label: string
  /** Display state: drawn with a different shape and border, never colour alone. */
  kind: 'here' | 'visited' | 'unexplored' | 'favorite' | 'player' | 'person'
}

export interface GraphEdge {
  id: string
  source: string
  target: string
  /** Drawn on the edge, e.g. a relationship. */
  label?: string
}

export interface GraphAction {
  label: string
  onSelect: () => void
}

interface GraphProps {
  nodes: GraphNode[]
  edges: GraphEdge[]
  /** A node was clicked or tapped. */
  onSelect: (id: string) => void
  /** Arrows from source to target (a relationship is one-sided). */
  directed?: boolean
  /** Context menu of a node (right click, long press); the list next to the graph offers the same. */
  actions?: (id: string) => GraphAction[]
  /** Shift and drag from one node to another (legacy shift-drag), e.g. to add a way. */
  onConnect?: (source: string, target: string) => void
}

interface Menu {
  x: number
  y: number
  items: GraphAction[]
}

// colours come from the theme's tokens at runtime (no colour values in design or features)
const token = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim()
/** Cytoscape's font-family parser takes double quotes only; the theme tokens use single ones. */
const fontToken = (name: string) => token(name).replaceAll("'", '"')

/**
 * Cytoscape drawing (FP-146 maps, FP-145 relationships). Hidden from assistive technology: the list next
 * to it is the equivalent (frontend/AGENTS.md §8). Cytoscape is loaded on demand; where it cannot draw (no
 * canvas), the list alone remains. Context menu and shift-drag are pointer additions only.
 */
export function Graph({ nodes, edges, onSelect, directed = false, actions, onConnect }: GraphProps) {
  const { t } = useTranslation()
  const box = useRef<HTMLDivElement>(null)
  const handlers = useRef({ onSelect, actions, onConnect })
  const [menu, setMenu] = useState<Menu | null>(null)
  const firstItem = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    handlers.current = { onSelect, actions, onConnect }
  })
  useEffect(() => firstItem.current?.focus(), [menu])
  useEffect(() => {
    let destroyed = false
    let destroy: (() => void) | undefined
    void import('cytoscape')
      .then(({ default: cytoscape }) => {
        if (destroyed || !box.current) return
        const graph = cytoscape({
          container: box.current,
          elements: [
            ...nodes.map((n) => ({ data: { id: n.id, label: n.label, kind: n.kind } })),
            ...edges.map((e) => ({ data: { id: e.id, source: e.source, target: e.target, label: e.label ?? '' } })),
          ],
          layout: { name: 'cose', animate: false },
          style: [
            {
              selector: 'node',
              style: {
                label: 'data(label)',
                color: token('--text-primary'),
                'background-color': token('--surface-raised'),
                'border-width': 2,
                'border-color': token('--border-strong'),
                'font-family': fontToken('--font-ui'),
                'font-size': 12,
                'text-valign': 'bottom',
                'text-margin-y': 4,
              },
            },
            { selector: 'node[kind = "here"], node[kind = "player"]', style: { shape: 'star', 'background-color': token('--accent-action'), 'border-color': token('--accent-action') } },
            { selector: 'node[kind = "favorite"]', style: { shape: 'diamond', 'border-color': token('--accent-highlight') } },
            { selector: 'node[kind = "unexplored"]', style: { 'border-style': 'dashed', opacity: 0.7 } },
            {
              selector: 'edge',
              style: {
                width: 2,
                'line-color': token('--border-strong'),
                'curve-style': 'bezier',
                label: 'data(label)',
                color: token('--text-muted'),
                'font-family': fontToken('--font-ui'),
                'font-size': 10,
                'text-background-color': token('--surface-sunken'),
                'text-background-opacity': 1,
                'target-arrow-shape': directed ? 'triangle' : 'none',
                'target-arrow-color': token('--border-strong'),
              },
            },
          ],
        })
        graph.on('tap', 'node', (event) => handlers.current.onSelect(String(event.target.id())))
        graph.on('cxttap', 'node', (event) => {
          const items = handlers.current.actions?.(String(event.target.id())) ?? []
          if (items.length > 0) setMenu({ ...event.renderedPosition, items })
        })
        graph.on('tap', () => setMenu(null))
        // shift + drag from node to node: nodes stay put and the view does not pan meanwhile
        let from: string | null = null
        const lock = (locked: boolean) => {
          graph.autoungrabify(locked)
          graph.userPanningEnabled(!locked)
        }
        const onKey = (event: KeyboardEvent) => {
          if (event.key === 'Shift' && handlers.current.onConnect) lock(event.type === 'keydown')
        }
        window.addEventListener('keydown', onKey)
        window.addEventListener('keyup', onKey)
        graph.on('tapstart', 'node', (event) => {
          const original = event.originalEvent as MouseEvent | undefined
          if (original?.shiftKey && handlers.current.onConnect) from = String(event.target.id())
        })
        graph.on('tapend', (event) => {
          const target = event.target as { isNode?: () => boolean; id?: () => string }
          const to = target.isNode?.() ? target.id?.() : undefined
          if (from && to && to !== from) handlers.current.onConnect?.(from, to)
          from = null
        })
        destroy = () => {
          window.removeEventListener('keydown', onKey)
          window.removeEventListener('keyup', onKey)
          graph.destroy()
        }
      })
      .catch(() => {
        // no canvas (e.g. in tests): the list is the full equivalent
      })
    return () => {
      destroyed = true
      destroy?.()
    }
  }, [nodes, edges, directed])
  return (
    <div className="relative">
      <div ref={box} data-testid="graph" aria-hidden="true" className="h-72 w-full rounded-lg border border-border-subtle bg-surface-sunken md:h-96" />
      {menu && (
        <div
          role="menu"
          aria-label={t('graph.menu')}
          style={{ left: menu.x, top: menu.y }} // the node's place on the canvas
          className="absolute z-10 flex flex-col gap-1 rounded-md border border-border-strong bg-surface-raised p-1 shadow-overlay"
          onKeyDown={(event) => event.key === 'Escape' && setMenu(null)}
        >
          {menu.items.map((item, index) => (
            <Button
              key={item.label}
              ref={index === 0 ? firstItem : undefined}
              role="menuitem"
              variant="ghost"
              className="justify-start"
              onClick={() => {
                setMenu(null)
                item.onSelect()
              }}
            >
              {item.label}
            </Button>
          ))}
          <Button role="menuitem" variant="ghost" className="justify-start" onClick={() => setMenu(null)}>
            {t('ui.close')}
          </Button>
        </div>
      )}
    </div>
  )
}
