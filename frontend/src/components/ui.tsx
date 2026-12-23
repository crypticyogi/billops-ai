import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { ApiError } from '../lib/api.ts'

export const linkClass = 'text-blue-700 underline-offset-2 hover:underline'
export const inputClass = 'rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm'
export const buttonClass =
  'rounded-md bg-blue-700 px-4 py-1.5 text-sm font-medium text-white hover:bg-blue-800 disabled:cursor-not-allowed disabled:bg-slate-300 disabled:text-slate-600'

export function Card({ title, children }: { title?: string; children: ReactNode }) {
  return (
    <section className="mt-6 rounded-lg border border-slate-200 bg-white p-5">
      {title && <h2 className="mb-3 font-semibold">{title}</h2>}
      {children}
    </section>
  )
}

/** Shows the loading and error states of a query, and the content once there is data. */
export function Loaded<T>({
  query,
  children,
}: {
  query: { data: T | undefined; error: Error | null; isPlaceholderData: boolean }
  children: (data: T) => ReactNode
}) {
  if (query.error) {
    const status = query.error instanceof ApiError ? query.error.status : undefined
    return <ErrorBox message={query.error.message} linkToStatus={!status || status >= 500} />
  }
  if (query.data === undefined) {
    return (
      <p role="status" className="mt-6 text-slate-600">
        Loading...
      </p>
    )
  }
  // Faded while the rows of the previous page or filter are still visible.
  return (
    <div aria-busy={query.isPlaceholderData} className={query.isPlaceholderData ? 'opacity-40' : ''}>
      {children(query.data)}
    </div>
  )
}

export function ErrorBox({ message, linkToStatus }: { message: string; linkToStatus: boolean }) {
  return (
    <div role="alert" className="mt-6 rounded-lg border border-red-200 bg-red-50 p-4 text-red-900">
      {message}{' '}
      {linkToStatus && (
        <Link to="/status" className="underline">
          Check system status
        </Link>
      )}
    </div>
  )
}

export type Column<T> = { header: string; cell: (row: T) => ReactNode; numeric?: boolean }

export function Table<T>({
  rows,
  columns,
  rowKey,
  empty = 'Nothing found.',
}: {
  rows: T[]
  columns: Column<T>[]
  rowKey: (row: T) => string | number
  empty?: string
}) {
  if (rows.length === 0) return <p className="text-sm text-slate-600">{empty}</p>
  const align = (column: Column<T>) =>
    column.numeric ? 'text-right tabular-nums whitespace-nowrap' : 'text-left'
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-slate-300 text-slate-600">
            {columns.map((column) => (
              <th key={column.header} scope="col" className={`px-2 py-2 font-medium ${align(column)}`}>
                {column.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((row) => (
            <tr key={rowKey(row)}>
              {columns.map((column) => (
                <td key={column.header} className={`px-2 py-2 ${align(column)}`}>
                  {column.cell(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/** A list of names and values, for example "Due date: 2026-12-01". */
export function Facts({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">
      {items.map(([name, value]) => (
        <div key={name}>
          <dt className="text-sm text-slate-600">{name}</dt>
          <dd className="mt-0.5 font-medium break-words">{value}</dd>
        </div>
      ))}
    </dl>
  )
}
