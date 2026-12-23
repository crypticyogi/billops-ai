import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { AgingChart } from '../components/billing.tsx'
import { Card, linkClass, Loaded } from '../components/ui.tsx'
import { useApi, type BillingSummary } from '../lib/api.ts'
import { useAsOf } from '../lib/asOf.tsx'
import { formatMoney } from '../lib/format.ts'

function Total({ name, amount, children }: { name: string; amount: string; children: ReactNode }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-5">
      <h2 className="text-sm text-slate-600">{name}</h2>
      <p className="mt-1 text-3xl font-semibold">{formatMoney(amount, 'EUR')}</p>
      <p className="mt-1 text-sm">{children}</p>
    </div>
  )
}

export function OverviewPage() {
  const { asOf } = useAsOf()
  const query = useApi<BillingSummary>('/api/reports/summary', { as_of: asOf })
  return (
    <>
      <h1 className="text-2xl font-semibold">Overview</h1>
      <Loaded query={query}>
        {(summary) => (
          <>
            <div className="mt-6 grid gap-6 sm:grid-cols-2">
              <Total name="Outstanding" amount={summary.outstanding_eur}>
                {summary.open_invoices} open invoices
              </Total>
              <Total name="Overdue" amount={summary.overdue_eur}>
                <Link to="/invoices?min_days_overdue=1" className={linkClass}>
                  {summary.overdue_invoices} overdue invoices
                </Link>
              </Total>
            </div>
            <Card title="How long invoices are overdue">
              <AgingChart aging={summary.aging} />
              <p className="mt-3 text-sm text-slate-600">
                Other currencies are converted to EUR by the backend.
              </p>
            </Card>
          </>
        )}
      </Loaded>
    </>
  )
}
