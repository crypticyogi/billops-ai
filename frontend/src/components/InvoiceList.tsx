import { keepPreviousData } from '@tanstack/react-query'
import { useApi, type InvoicePage } from '../lib/api.ts'
import { useAsOf } from '../lib/asOf.tsx'
import { formatMoney } from '../lib/format.ts'
import { InvoiceTable } from './billing.tsx'
import {
  OVERDUE_OPTIONS,
  PAGE_SIZE,
  Pager,
  SearchFilter,
  SelectFilter,
  useFilters,
} from './filters.tsx'
import { Card, Loaded } from './ui.tsx'

const STATUS_OPTIONS: [string, string][] = [
  ['', 'All'],
  ['unpaid', 'Unpaid'],
  ['partially_paid', 'Partially paid'],
  ['paid', 'Paid'],
]

/** Invoices with filters and paging, for all customers or for one. */
export function InvoiceList({ customerNumber }: { customerNumber?: string }) {
  const { asOf } = useAsOf()
  const filters = useFilters()
  const query = useApi<InvoicePage>(
    '/api/invoices',
    {
      as_of: asOf,
      customer_number: customerNumber,
      customer_search: customerNumber ? undefined : filters.get('customer'),
      payment_status: filters.get('payment_status'),
      min_days_overdue: filters.get('min_days_overdue'),
      limit: PAGE_SIZE,
      offset: (filters.page - 1) * PAGE_SIZE,
    },
    { placeholderData: keepPreviousData },
  )

  return (
    <Card title={customerNumber && 'Invoices'}>
      <div className="mb-4 flex flex-wrap items-end gap-4">
        {!customerNumber && (
          <SearchFilter
            label="Customer"
            value={filters.get('customer')}
            onSearch={(value) => filters.set('customer', value)}
          />
        )}
        <SelectFilter
          label="Payment status"
          value={filters.get('payment_status')}
          options={STATUS_OPTIONS}
          onChange={(value) => filters.set('payment_status', value)}
        />
        <SelectFilter
          label="Days overdue"
          value={filters.get('min_days_overdue')}
          options={OVERDUE_OPTIONS}
          onChange={(value) => filters.set('min_days_overdue', value)}
        />
      </div>
      <Loaded query={query}>
        {(data) => (
          <>
            <p className="mb-2 text-sm text-slate-600">
              {data.total_count} invoices, {formatMoney(data.total_outstanding_eur, 'EUR')}{' '}
              outstanding
            </p>
            <InvoiceTable invoices={data.items} showCustomer={!customerNumber} />
            <Pager
              page={filters.page}
              totalCount={data.total_count}
              onChange={(page) => filters.set('page', page)}
            />
          </>
        )}
      </Loaded>
    </Card>
  )
}
