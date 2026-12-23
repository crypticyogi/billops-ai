import { useEffect, useRef } from 'react'
import { useSearchParams } from 'react-router'
import { buttonClass, inputClass } from './ui.tsx'

export const PAGE_SIZE = 20

export const OVERDUE_OPTIONS: [string, string][] = [
  ['', 'All'],
  ['1', 'Overdue'],
  ['31', 'More than 30 days overdue'],
  ['61', 'More than 60 days overdue'],
  ['91', 'More than 90 days overdue'],
]

/** Filters and page number live in the URL, so the back button and bookmarks work. */
export function useFilters() {
  const [params, setParams] = useSearchParams()
  const page = Math.max(1, Math.floor(Number(params.get('page'))) || 1)

  function set(name: string, value: string) {
    const next = new URLSearchParams(params)
    next.delete('page') // a new filter starts at page 1, and page 1 needs no parameter
    if (value) next.set(name, value)
    else next.delete(name)
    setParams(next)
  }

  return { get: (name: string) => params.get(name) ?? '', set, page }
}

export function SelectFilter({
  label,
  value,
  options,
  onChange,
}: {
  label: string
  value: string
  options: [string, string][]
  onChange: (value: string) => void
}) {
  return (
    <label className="text-sm text-slate-600">
      {label}
      <select
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className={`mt-1 block text-slate-900 ${inputClass}`}
      >
        {options.map(([key, text]) => (
          <option key={key} value={key}>
            {text}
          </option>
        ))}
      </select>
    </label>
  )
}

export function SearchFilter({
  label,
  value,
  onSearch,
}: {
  label: string
  value: string
  onSearch: (value: string) => void
}) {
  const input = useRef<HTMLInputElement>(null)
  // Follow the URL, for example after the back button.
  useEffect(() => {
    input.current!.value = value
  }, [value])

  return (
    <form
      className="flex items-end gap-2"
      onSubmit={(event) => {
        event.preventDefault()
        onSearch(input.current!.value.trim())
      }}
    >
      <label className="text-sm text-slate-600">
        {label}
        <input
          ref={input}
          type="search"
          maxLength={200}
          placeholder="Name or number"
          className={`mt-1 block text-slate-900 ${inputClass}`}
        />
      </label>
      <button className={buttonClass}>Search</button>
    </form>
  )
}

export function Pager({
  page,
  totalCount,
  onChange,
}: {
  page: number
  totalCount: number
  onChange: (page: string) => void
}) {
  const pages = Math.max(1, Math.ceil(totalCount / PAGE_SIZE))
  if (pages === 1 && page === 1) return null
  const button = 'rounded-md border border-slate-300 px-3 py-1 disabled:text-slate-400'
  return (
    <nav aria-label="Pages" className="mt-4 flex items-center gap-3 text-sm">
      <button
        className={button}
        disabled={page === 1}
        onClick={() => onChange(String(Math.min(page - 1, pages)))}
      >
        Previous
      </button>
      <span>
        Page {page} of {pages}
      </span>
      <button
        className={button}
        disabled={page >= pages}
        onClick={() => onChange(String(page + 1))}
      >
        Next
      </button>
    </nav>
  )
}
