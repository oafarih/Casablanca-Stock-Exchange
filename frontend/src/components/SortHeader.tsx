import type { Sort } from '../table.ts'

export type Column<K extends string> = { key: K; label: string; numeric: boolean }

type Props<K extends string> = {
  columns: readonly Column<K>[]
  sort: Sort<K> | null
  onSort: (key: K) => void
}

export function SortHeader<K extends string>({ columns, sort, onSort }: Props<K>) {
  return (
    <thead>
      <tr>
        {columns.map((column) => (
          <th
            scope="col"
            key={column.key}
            aria-sort={sort?.key === column.key ? sort.direction : undefined}
            className={column.numeric ? undefined : 'text-cell'}
          >
            <button type="button" className="sort-button" onClick={() => onSort(column.key)}>
              {column.label}
              <span aria-hidden="true" className="sort-mark">
                {sort?.key === column.key ? (sort.direction === 'ascending' ? '↑' : '↓') : ''}
              </span>
            </button>
          </th>
        ))}
      </tr>
    </thead>
  )
}
