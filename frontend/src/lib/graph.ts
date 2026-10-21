/** Ways go both ways (FP-063): a graph draws one line per pair of places, not one per direction. */
export function onePerPair<T extends { source: string; target: string }>(edges: readonly T[]): T[] {
  const seen = new Set<string>()
  return edges.filter(({ source, target }) => {
    const key = [source, target].sort().join('\n')
    if (seen.has(key)) return false
    seen.add(key)
    return true
  })
}
