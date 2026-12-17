export type SortDirection = 'ascending' | 'descending'
export type Sort<K extends string> = { key: K; direction: SortDirection }

type Cell = string | number | boolean | null

export function sortRows<T extends Record<K, Cell>, K extends string>(rows: readonly T[], sort: Sort<K> | null): T[] {
  if (sort === null) return [...rows]
  const sign = sort.direction === 'ascending' ? 1 : -1
  return [...rows].sort((left, right) => {
    const a = left[sort.key]
    const b = right[sort.key]
    if (a === null || b === null) return a === b ? 0 : a === null ? 1 : -1
    if (typeof a === 'string' && typeof b === 'string') return sign * a.localeCompare(b)
    return sign * (Number(a) - Number(b))
  })
}

export function nextSort<K extends string>(current: Sort<K> | null, key: K, textKeys: readonly K[]): Sort<K> {
  if (current?.key === key) {
    return { key, direction: current.direction === 'ascending' ? 'descending' : 'ascending' }
  }
  return { key, direction: textKeys.includes(key) ? 'ascending' : 'descending' }
}
