import { keepPreviousData } from '@tanstack/react-query'
import { Link, useParams } from 'react-router'
import { CurrencyTable, CustomerTable } from '../components/billing.tsx'
import { PAGE_SIZE, Pager, SearchFilter, useFilters } from '../components/filters.tsx'
import { InvoiceList } from '../components/InvoiceList.tsx'
import { Card, Facts, linkClass, Loaded } from '../components/ui.tsx'
import { useApi, type CustomerDetail, type CustomerPage as CustomerList } from '../lib/api.ts'
import { useAsOf } from '../lib/asOf.tsx'
import { formatMoney } from '../lib/format.ts'

export function CustomersPage() {
  const { asOf } = useAsOf()
  const filters = useFilters()
  const query = useApi<CustomerList>(
    '/api/customers',
    {
      as_of: asOf,
      search: filters.get('search'),
      limit: PAGE_SIZE,
      offset: (filters.page - 1) * PAGE_SIZE,
    },
    { placeholderData: keepPreviousData },
  )
  return (
    <>
      <h1 className="text-2xl font-semibold">Customers</h1>
      <Card>
        <div className="mb-4">
          <SearchFilter
            label="Customer"
            value={filters.get('search')}
            onSearch={(value) => filters.set('search', value)}
          />
        </div>
        <Loaded query={query}>
          {(data) => (
            <>
              <p className="mb-2 text-sm text-slate-600">{data.total_count} customers</p>
              <CustomerTable customers={data.items} />
              <Pager
                page={filters.page}
                totalCount={data.total_count}
                onChange={(page) => filters.set('page', page)}
              />
            </>
          )}
        </Loaded>
      </Card>
    </>
  )
}

export function CustomerPage() {
  const number = useParams().number!
  const { asOf } = useAsOf()
  const query = useApi<CustomerDetail>(`/api/customers/${encodeURIComponent(number)}`, {
    as_of: asOf,
  })
  return (
    <>
      <Link to="/customers" className={`text-sm ${linkClass}`}>
        All customers
      </Link>
      <Loaded query={query}>
        {({ customer, email, by_currency }) => (
          <>
            <h1 className="text-2xl font-semibold">{customer.name}</h1>
            <Card>
              <Facts
                items={[
                  ['Number', customer.customer_number],
                  ['Country', customer.country],
                  ['Email', email],
                  ['Open invoices', customer.open_invoices],
                  ['Overdue invoices', customer.overdue_invoices],
                  ['Outstanding', formatMoney(customer.outstanding_eur, 'EUR')],
                  ['Overdue', formatMoney(customer.overdue_eur, 'EUR')],
                ]}
              />
            </Card>
            <Card title="Balance by currency">
              <CurrencyTable balances={by_currency} />
            </Card>
            <InvoiceList customerNumber={number} />
          </>
        )}
      </Loaded>
    </>
  )
}
