/** Views of billing data. The pages and the assistant use the same ones. */

import { Link } from 'react-router'
import type {
  AgingBucket,
  CurrencyBalance,
  CustomerBalance,
  InvoiceDetail,
  InvoiceSummary,
  TopCustomers,
} from '../lib/api.ts'
import { formatMoney, formatQuantity } from '../lib/format.ts'
import { Facts, linkClass, Table } from './ui.tsx'

const STATUS = {
  draft: ['Draft', 'bg-slate-200 text-slate-700'],
  void: ['Void', 'bg-slate-200 text-slate-700'],
  unpaid: ['Unpaid', 'bg-red-100 text-red-800'],
  partially_paid: ['Partially paid', 'bg-amber-100 text-amber-900'],
  paid: ['Paid', 'bg-green-100 text-green-800'],
  issued: ['Issued', 'bg-slate-200 text-slate-700'],
} as const

function StatusBadge({ invoice }: { invoice: InvoiceSummary }) {
  const [label, color] = STATUS[invoice.payment_status ?? invoice.status]
  return (
    <span className={`rounded-full px-2 py-0.5 text-xs whitespace-nowrap ${color}`}>{label}</span>
  )
}

function CustomerLink({ number, name }: { number: string; name: string }) {
  return (
    <Link to={`/customers/${encodeURIComponent(number)}`} className={linkClass}>
      {name}
    </Link>
  )
}

export function InvoiceTable({
  invoices,
  showCustomer = true,
}: {
  invoices: InvoiceSummary[]
  showCustomer?: boolean
}) {
  return (
    <Table
      rows={invoices}
      rowKey={(i) => i.invoice_number}
      empty="No invoices found."
      columns={[
        {
          header: 'Invoice',
          cell: (i) => (
            <Link
              to={`/invoices/${encodeURIComponent(i.invoice_number)}`}
              className={`whitespace-nowrap ${linkClass}`}
            >
              {i.invoice_number}
            </Link>
          ),
        },
        ...(showCustomer
          ? [
              {
                header: 'Customer',
                cell: (i: InvoiceSummary) => (
                  <CustomerLink number={i.customer_number} name={i.customer_name} />
                ),
              },
            ]
          : []),
        { header: 'Status', cell: (i) => <StatusBadge invoice={i} /> },
        { header: 'Due date', cell: (i) => i.due_date, numeric: true },
        { header: 'Days overdue', cell: (i) => i.days_overdue || '–', numeric: true },
        { header: 'Total', cell: (i) => formatMoney(i.total_amount, i.currency), numeric: true },
        {
          header: 'Outstanding',
          cell: (i) => formatMoney(i.outstanding_amount, i.currency),
          numeric: true,
        },
      ]}
    />
  )
}

export function InvoiceDetailView({ detail }: { detail: InvoiceDetail }) {
  const { invoice, lines, payments } = detail
  const money = (amount: string) => formatMoney(amount, invoice.currency)
  return (
    <div className="space-y-6">
      <Facts
        items={[
          ['Invoice', invoice.invoice_number],
          [
            'Customer',
            <CustomerLink number={invoice.customer_number} name={invoice.customer_name} />,
          ],
          ['Status', <StatusBadge invoice={invoice} />],
          ['Days overdue', invoice.days_overdue || '–'],
          ['Issue date', invoice.issue_date],
          ['Due date', invoice.due_date],
          ['Net', money(detail.net_amount)],
          ['Tax', money(detail.tax_amount)],
          ['Total', money(invoice.total_amount)],
          ['Paid', money(invoice.paid_amount)],
          ['Outstanding', money(invoice.outstanding_amount)],
          ...(invoice.currency === 'EUR'
            ? []
            : [['Outstanding in EUR', formatMoney(invoice.outstanding_eur, 'EUR')] as [string, string]]),
        ]}
      />
      <div>
        <h3 className="mb-1 font-medium">Lines</h3>
        <Table
          rows={lines}
          rowKey={(line) => line.line_number}
          columns={[
            { header: 'Description', cell: (line) => line.description },
            { header: 'Quantity', cell: (line) => formatQuantity(line.quantity), numeric: true },
            { header: 'Unit price', cell: (line) => money(line.unit_price), numeric: true },
            { header: 'Net amount', cell: (line) => money(line.net_amount), numeric: true },
          ]}
        />
      </div>
      <div>
        <h3 className="mb-1 font-medium">Payments</h3>
        <Table
          rows={payments.map((payment, index) => ({ ...payment, index }))}
          rowKey={(payment) => payment.index}
          empty="No payments up to this date."
          columns={[
            { header: 'Date', cell: (payment) => payment.payment_date },
            { header: 'Status', cell: (payment) => payment.status },
            { header: 'Amount', cell: (payment) => money(payment.amount), numeric: true },
          ]}
        />
        {payments.some((payment) => payment.status !== 'completed') && (
          <p className="mt-2 text-sm text-slate-600">
            Only completed payments reduce the outstanding balance.
          </p>
        )}
      </div>
    </div>
  )
}

export function CustomerTable({ customers }: { customers: CustomerBalance[] }) {
  return (
    <Table
      rows={customers}
      rowKey={(c) => c.customer_number}
      empty="No customers found."
      columns={[
        { header: 'Number', cell: (c) => c.customer_number },
        { header: 'Name', cell: (c) => <CustomerLink number={c.customer_number} name={c.name} /> },
        { header: 'Country', cell: (c) => c.country },
        { header: 'Open invoices', cell: (c) => c.open_invoices, numeric: true },
        { header: 'Overdue invoices', cell: (c) => c.overdue_invoices, numeric: true },
        {
          header: 'Outstanding',
          cell: (c) => formatMoney(c.outstanding_eur, 'EUR'),
          numeric: true,
        },
        { header: 'Overdue', cell: (c) => formatMoney(c.overdue_eur, 'EUR'), numeric: true },
      ]}
    />
  )
}

export function TopCustomersTable({ customers }: { customers: TopCustomers['items'] }) {
  return (
    <Table
      rows={customers}
      rowKey={(c) => c.customer_number}
      empty="No customers found."
      columns={[
        { header: 'Customer', cell: (c) => <CustomerLink number={c.customer_number} name={c.name} /> },
        { header: 'Invoices', cell: (c) => c.invoice_count, numeric: true },
        { header: 'Most days overdue', cell: (c) => c.max_days_overdue || '–', numeric: true },
        {
          header: 'Outstanding',
          cell: (c) => formatMoney(c.outstanding_eur, 'EUR'),
          numeric: true,
        },
      ]}
    />
  )
}

export function CurrencyTable({ balances }: { balances: CurrencyBalance[] }) {
  return (
    <Table
      rows={balances}
      rowKey={(b) => b.currency}
      empty="No outstanding balance."
      columns={[
        { header: 'Currency', cell: (b) => b.currency },
        {
          header: 'Outstanding',
          cell: (b) => formatMoney(b.outstanding_amount, b.currency),
          numeric: true,
        },
        {
          header: 'Converted to EUR',
          cell: (b) => formatMoney(b.outstanding_eur, 'EUR'),
          numeric: true,
        },
      ]}
    />
  )
}

const BUCKETS: Record<AgingBucket['bucket'], string> = {
  not_due: 'Not due yet',
  '1-30': '1–30 days',
  '31-60': '31–60 days',
  '61-90': '61–90 days',
  over_90: 'Over 90 days',
}

/** A bar chart that is also a table, so every amount can be read exactly. */
export function AgingChart({ aging }: { aging: AgingBucket[] }) {
  // Numbers are only used for the length of the bars, never for an amount on screen.
  const largest = Math.max(...aging.map((b) => Number(b.outstanding_eur)))
  const width = (b: AgingBucket) =>
    largest > 0 ? `${Math.max(0, (Number(b.outstanding_eur) / largest) * 100)}%` : '0%'
  return (
    <table className="w-full text-sm">
      <thead className="text-slate-600">
        <tr>
          <th scope="col" className="py-1 text-left font-medium">
            Overdue
          </th>
          <td className="hidden sm:table-cell" />
          <th scope="col" className="px-3 py-1 text-right font-medium">
            Invoices
          </th>
          <th scope="col" className="py-1 text-right font-medium">
            Outstanding
          </th>
        </tr>
      </thead>
      <tbody>
        {aging.map((b) => (
          <tr key={b.bucket}>
            <th scope="row" className="py-2 pr-4 text-left font-normal whitespace-nowrap">
              {BUCKETS[b.bucket]}
            </th>
            <td className="hidden w-full border-l border-slate-300 sm:table-cell">
              <div className="h-5 rounded-r bg-blue-600" style={{ width: width(b) }} />
            </td>
            <td className="px-3 text-right tabular-nums">{b.invoice_count}</td>
            <td className="text-right whitespace-nowrap tabular-nums">
              {formatMoney(b.outstanding_eur, 'EUR')}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
