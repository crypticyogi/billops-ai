import { cleanup, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import type { BillingSummary, InvoiceSummary } from '../lib/api.ts'
import { renderApp } from '../test/renderApp.tsx'

const SUMMARY: BillingSummary = {
  as_of: '2026-12-15',
  open_invoices: 3,
  overdue_invoices: 2,
  // Deliberately not the sum of the parts: the page must show the backend's total.
  outstanding_eur: '1726989.33',
  overdue_eur: '1068956.11',
  by_currency: [{ currency: 'CHF', outstanding_amount: '117609.00', outstanding_eur: '124230.38' }],
  aging: [
    { bucket: 'not_due', invoice_count: 1, outstanding_eur: '1000.00' },
    { bucket: '1-30', invoice_count: 1, outstanding_eur: '500.00' },
    { bucket: '31-60', invoice_count: 0, outstanding_eur: '-20.00' },
    { bucket: '61-90', invoice_count: 0, outstanding_eur: '0.00' },
    { bucket: 'over_90', invoice_count: 1, outstanding_eur: '250.00' },
  ],
}

const INVOICE: InvoiceSummary = {
  invoice_number: 'INV-00001',
  customer_number: 'C-0001',
  customer_name: 'Cedar Foods SAS',
  status: 'issued',
  payment_status: 'partially_paid',
  issue_date: '2026-10-01',
  due_date: '2026-10-31',
  days_overdue: 45,
  currency: 'USD',
  total_amount: '2000.00',
  paid_amount: '500.00',
  outstanding_amount: '1500.00',
  outstanding_eur: '1367.55',
}

/** Replies by path and records every requested URL. */
function backend(replies: Record<string, unknown>) {
  const urls: URL[] = []
  const fetchMock = async (input: RequestInfo | URL) => {
    const url = new URL(String(input), 'http://localhost')
    urls.push(url)
    const reply = replies[url.pathname]
    return reply ? Response.json(reply) : Response.json({ detail: 'Not found' }, { status: 404 })
  }
  const last = () => Object.fromEntries(urls.at(-1)!.searchParams)
  return { fetchMock, last }
}

const invoicePage = (total_count: number) => ({
  '/api/invoices': {
    as_of: '2026-12-15',
    total_count,
    total_outstanding_eur: '1367.55',
    items: [INVOICE],
  },
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

test('overview shows the totals and the aging chart for the demo date', async () => {
  const { fetchMock, last } = backend({ '/api/reports/summary': SUMMARY })
  renderApp('/', fetchMock)
  await screen.findByText('1,726,989.33 EUR')
  expect(screen.getByText('1,068,956.11 EUR')).toBeTruthy()
  expect(last()).toEqual({ as_of: '2026-12-15' })

  const widths = screen
    .getAllByRole('row')
    .slice(1)
    .map((row) => row.querySelector('div')!.style.width)
  expect(widths).toEqual(['100%', '50%', '0%', '0%', '25%'])
})

test('a new date reloads the data, half-typed dates are ignored', async () => {
  const { fetchMock, last } = backend({ '/api/reports/summary': SUMMARY })
  renderApp('/', fetchMock)
  await screen.findByText('1,726,989.33 EUR')
  const input = screen.getByLabelText('As of')
  fireEvent.change(input, { target: { value: '0002-06-30' } })
  expect(last()).toEqual({ as_of: '2026-12-15' })
  fireEvent.change(input, { target: { value: '2026-06-30' } })
  await waitFor(() => expect(last()).toEqual({ as_of: '2026-06-30' }))
})

test('invoice filters and paging are sent to the backend', async () => {
  const { fetchMock, last } = backend(invoicePage(45))
  renderApp('/invoices', fetchMock)
  await screen.findByText('Page 1 of 3')
  expect(within(screen.getByRole('table')).getByText('Partially paid')).toBeTruthy()
  expect(screen.getByText('1,500.00 USD')).toBeTruthy()

  fireEvent.click(screen.getByText('Next'))
  await screen.findByText('Page 2 of 3')
  await waitFor(() => expect(last()).toMatchObject({ limit: '20', offset: '20' }))

  // A filter goes back to page 1. Otherwise the result could look empty.
  fireEvent.change(screen.getByLabelText('Days overdue'), { target: { value: '31' } })
  await waitFor(() => expect(last()).toMatchObject({ min_days_overdue: '31', offset: '0' }))

  fireEvent.change(screen.getByLabelText('Customer'), { target: { value: ' cedar ' } })
  fireEvent.click(screen.getByText('Search'))
  await waitFor(() =>
    expect(last()).toMatchObject({ customer_search: 'cedar', min_days_overdue: '31' }),
  )
})

test('invoice page shows lines and explains payments that do not count', async () => {
  const { fetchMock } = backend({
    '/api/invoices/INV-00001': {
      as_of: '2026-12-15',
      invoice: INVOICE,
      net_amount: '1680.67',
      tax_amount: '319.33',
      lines: [
        {
          line_number: 1,
          description: 'Consulting',
          quantity: '2.000',
          unit_price: '840.34',
          net_amount: '1680.67',
        },
      ],
      payments: [{ payment_date: '2026-11-01', amount: '500.00', status: 'pending' }],
    },
  })
  renderApp('/invoices/INV-00001', fetchMock)
  await screen.findByText('Consulting')
  expect(screen.getByText('1,367.55 EUR')).toBeTruthy()
  expect(screen.getByText(/Only completed payments/)).toBeTruthy()
})

test('customer page lists only the invoices of that customer', async () => {
  const { fetchMock, last } = backend({
    ...invoicePage(1),
    '/api/customers/C-0001': {
      as_of: '2026-12-15',
      customer: {
        customer_number: 'C-0001',
        name: 'Cedar Foods SAS',
        country: 'FR',
        open_invoices: 1,
        overdue_invoices: 1,
        outstanding_eur: '1367.55',
        overdue_eur: '1367.55',
      },
      email: 'billing@cedar.example',
      by_currency: SUMMARY.by_currency,
    },
  })
  renderApp('/customers/C-0001', fetchMock)
  await screen.findByText('INV-00001')
  expect(screen.getByText('billing@cedar.example')).toBeTruthy()
  expect(last()).toMatchObject({ customer_number: 'C-0001' })
})

test('customer search is sent to the backend', async () => {
  const { fetchMock, last } = backend({
    '/api/customers': { as_of: '2026-12-15', total_count: 0, items: [] },
  })
  renderApp('/customers?search=nobody', fetchMock)
  await screen.findByText('No customers found.')
  expect(last()).toMatchObject({ search: 'nobody' })
})

test('reports show top customers and balances by currency', async () => {
  const { fetchMock } = backend({
    '/api/reports/summary': SUMMARY,
    '/api/reports/top-customers': {
      as_of: '2026-12-15',
      min_days_overdue: 0,
      items: [
        {
          customer_number: 'C-0032',
          name: 'Granite Textiles GmbH',
          invoice_count: 7,
          outstanding_eur: '108494.25',
          max_days_overdue: 342,
        },
      ],
    },
  })
  renderApp('/reports', fetchMock)
  await screen.findByText('108,494.25 EUR')
  expect(await screen.findByText('117,609.00 CHF')).toBeTruthy()
  expect(screen.getByText('1,726,989.33 EUR')).toBeTruthy()
})

test('shows the reason when the backend refuses a request', async () => {
  const { fetchMock } = backend({})
  renderApp('/invoices/INV-99999', fetchMock)
  expect((await screen.findByRole('alert')).textContent).toContain('Not found')
})

test('shows an error when the backend is stopped', async () => {
  renderApp('/', () => Promise.reject(new TypeError('Failed to fetch')))
  expect((await screen.findByRole('alert')).textContent).toContain('backend is not reachable')
})
