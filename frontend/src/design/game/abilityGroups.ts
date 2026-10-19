const ORDER = ['Active', 'Passive', 'Triggered']

/** Display only: abilities grouped by type (Active, Passive, Triggered, then any other), order kept within. */
export function groupByType<T extends { type: string }>(abilities: readonly T[]): { type: string; abilities: T[] }[] {
  const types = [...new Set(abilities.map((a) => a.type))].sort(
    (a, b) => (ORDER.indexOf(a) + 1 || ORDER.length + 1) - (ORDER.indexOf(b) + 1 || ORDER.length + 1),
  )
  return types.map((type) => ({ type, abilities: abilities.filter((a) => a.type === type) }))
}
