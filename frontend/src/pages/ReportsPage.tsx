import { keepPreviousData } from '@tanstack/react-query'
import { CurrencyTable, TopCustomersTable } from '../components/billing.tsx'
import { OVERDUE_OPTIONS, SelectFilter, useFilters } from '../components/filters.tsx'
import { Card, Loaded } from '../components/ui.tsx'
import { useApi, type BillingSummary, type TopCustomers } from '../lib/api.ts'
import { useAsOf } from '../lib/asOf.tsx'
import { formatMoney } from '../lib/format.ts'

export function ReportsPage() {
  const { asOf } = useAsOf()
  const filters = useFilters()
  const summary = useApi<BillingSummary>('/api/reports/summary', { as_of: asOf })
  const top = useApi<TopCustomers>(
    '/api/reports/top-customers',
    { as_of: asOf, min_days_overdue: filters.get('min_days_overdue'), limit: 10 },
    { placeholderData: keepPreviousData },
  )
  return (
    <>
      <h1 className="text-2xl font-semibold">Reports</h1>
      <Card title="Top 10 customers by outstanding balance">
        <div className="mb-4">
          <SelectFilter
            label="Invoices to count"
            value={filters.get('min_days_overdue')}
            options={OVERDUE_OPTIONS}
            onChange={(value) => filters.set('min_days_overdue', value)}
          />
        </div>
        <Loaded query={top}>{(data) => <TopCustomersTable customers={data.items} />}</Loaded>
      </Card>
      <Card title="Outstanding balance by currency">
        <Loaded query={summary}>
          {(data) => (
            <>
              <CurrencyTable balances={data.by_currency} />
              <p className="mt-3 text-right text-sm">
                Total: <strong>{formatMoney(data.outstanding_eur, 'EUR')}</strong>
              </p>
            </>
          )}
        </Loaded>
      </Card>
    </>
  )
}
