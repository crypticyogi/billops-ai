import { Link, useParams } from 'react-router'
import { InvoiceDetailView } from '../components/billing.tsx'
import { InvoiceList } from '../components/InvoiceList.tsx'
import { InvoiceReminders } from '../components/reminders.tsx'
import { Card, linkClass, Loaded } from '../components/ui.tsx'
import { useApi, type InvoiceDetail } from '../lib/api.ts'
import { useAsOf } from '../lib/asOf.tsx'

export function InvoicesPage() {
  return (
    <>
      <h1 className="text-2xl font-semibold">Invoices</h1>
      <InvoiceList />
    </>
  )
}

export function InvoicePage() {
  const number = useParams().number!
  const { asOf } = useAsOf()
  const query = useApi<InvoiceDetail>(`/api/invoices/${encodeURIComponent(number)}`, {
    as_of: asOf,
  })
  return (
    <>
      <Link to="/invoices" className={`text-sm ${linkClass}`}>
        All invoices
      </Link>
      <h1 className="text-2xl font-semibold">{number}</h1>
      <Loaded query={query}>
        {(detail) => (
          <>
            <Card>
              <InvoiceDetailView detail={detail} />
            </Card>
            {detail.invoice.status === 'issued' && <InvoiceReminders invoiceNumber={number} />}
          </>
        )}
      </Loaded>
    </>
  )
}
