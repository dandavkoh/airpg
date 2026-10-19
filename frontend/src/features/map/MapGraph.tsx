import { useEffect, useRef } from 'react'

export interface GraphNode {
  id: string
  label: string
  /** Display state: drawn with a different shape and border, never colour alone. */
  kind: 'here' | 'visited' | 'unexplored' | 'favorite'
}

export interface GraphEdge {
  id: string
  source: string
  target: string
}

interface MapGraphProps {
  nodes: GraphNode[]
  edges: GraphEdge[]
  /** A node was clicked or tapped. */
  onSelect: (id: string) => void
}

// colours come from the theme's tokens at runtime (no colour values in features)
const token = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim()

/**
 * Cytoscape drawing of a map (FP-146). Hidden from assistive technology: the list next to it is the
 * equivalent (frontend/AGENTS.md §8). Cytoscape is loaded on demand; where it cannot draw (no canvas),
 * the list alone remains.
 */
export function MapGraph({ nodes, edges, onSelect }: MapGraphProps) {
  const box = useRef<HTMLDivElement>(null)
  const select = useRef(onSelect)
  useEffect(() => {
    select.current = onSelect
  })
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
            ...edges.map((e) => ({ data: { id: e.id, source: e.source, target: e.target } })),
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
                'font-family': token('--font-ui'),
                'font-size': 12,
                'text-valign': 'bottom',
                'text-margin-y': 4,
              },
            },
            { selector: 'node[kind = "here"]', style: { shape: 'star', 'background-color': token('--accent-action'), 'border-color': token('--accent-action') } },
            { selector: 'node[kind = "favorite"]', style: { shape: 'diamond', 'border-color': token('--accent-highlight') } },
            { selector: 'node[kind = "unexplored"]', style: { 'border-style': 'dashed', opacity: 0.7 } },
            { selector: 'edge', style: { width: 2, 'line-color': token('--border-strong'), 'curve-style': 'bezier' } },
          ],
        })
        graph.on('tap', 'node', (event) => select.current(String(event.target.id())))
        destroy = () => graph.destroy()
      })
      .catch(() => {
        // no canvas (e.g. in tests): the list is the full equivalent
      })
    return () => {
      destroyed = true
      destroy?.()
    }
  }, [nodes, edges])
  return <div ref={box} data-testid="map-graph" aria-hidden="true" className="h-72 w-full rounded-lg border border-border-subtle bg-surface-sunken md:h-96" />
}
