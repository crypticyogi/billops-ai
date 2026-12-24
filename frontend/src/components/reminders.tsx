/** Views of payment reminders, shared by the approvals, invoice and assistant pages. */

import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router'
import { post, useApi, type Reminder, type ReminderPage, type ReminderStatus } from '../lib/api.ts'
import { useAsOf } from '../lib/asOf.tsx'
import { formatMoney } from '../lib/format.ts'
import { useRole } from '../lib/role.tsx'
import { buttonClass, Card, ErrorBox, linkClass, Loaded, Table } from './ui.tsx'

export const LEVEL_NAMES = {
  first: 'First reminder',
  second: 'Second reminder',
  final: 'Final notice',
}

const STATUS: Record<ReminderStatus, [string, string]> = {
  pending: ['Waiting for approval', 'bg-amber-100 text-amber-900'],
  approved: ['Approved', 'bg-green-100 text-green-800'],
  rejected: ['Rejected', 'bg-red-100 text-red-800'],
  outdated: ['Outdated', 'bg-slate-200 text-slate-700'],
}

export function ReminderBadge({ status }: { status: ReminderStatus }) {
  const [label, color] = STATUS[status]
  return (
    <span className={`rounded-full px-2 py-0.5 text-xs whitespace-nowrap ${color}`}>{label}</span>
  )
}

export function ReminderTable({ reminders }: { reminders: Reminder[] }) {
  return (
    <Table
      rows={reminders}
      rowKey={(r) => r.id}
      empty="No reminders found."
      columns={[
        {
          header: 'Reminder',
          cell: (r) => (
            <Link to={`/approvals/${r.id}`} className={linkClass}>
              {LEVEL_NAMES[r.level]} for {r.invoice_number}
            </Link>
          ),
        },
        { header: 'Customer', cell: (r) => r.customer_name },
        { header: 'Status', cell: (r) => <ReminderBadge status={r.status} /> },
        { header: 'Drafted by', cell: (r) => (r.agent_run_id ? 'Assistant' : 'User') },
        { header: 'Data as of', cell: (r) => r.as_of, numeric: true },
        {
          header: 'Open amount',
          cell: (r) => formatMoney(r.outstanding_amount, r.currency),
          numeric: true,
        },
      ]}
    />
  )
}

/** The exact message, as text. It is never interpreted as HTML. */
export function Message({
  recipient,
  subject,
  body,
}: {
  recipient: string
  subject: string
  body: string
}) {
  return (
    <div className="rounded-md border border-slate-200 bg-slate-50 p-4 text-sm">
      <p>To: {recipient}</p>
      <p>Subject: {subject}</p>
      <p className="mt-3 whitespace-pre-line">{body}</p>
    </div>
  )
}

/** Existing reminders of one invoice, and a button for a new draft. */
export function InvoiceReminders({ invoiceNumber }: { invoiceNumber: string }) {
  const { asOf } = useAsOf()
  const { role } = useRole()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const query = useApi<ReminderPage>('/api/reminders', { invoice_number: invoiceNumber })
  const draft = useMutation({
    mutationFn: async (): Promise<Reminder> =>
      (await post('/api/reminders', role, { invoice_number: invoiceNumber, as_of: asOf })).json(),
    onSuccess: (reminder) => {
      void queryClient.invalidateQueries()
      void navigate(`/approvals/${reminder.id}`)
    },
  })
  return (
    <Card title="Reminders">
      <Loaded query={query}>{(data) => <ReminderTable reminders={data.items} />}</Loaded>
      <button
        className={`mt-4 ${buttonClass}`}
        disabled={draft.isPending}
        onClick={() => draft.mutate()}
      >
        Draft reminder
      </button>
      <p className="mt-2 text-sm text-slate-600">
        Nothing is sent. The draft first needs an approval.
      </p>
      {draft.error && <ErrorBox message={draft.error.message} linkToStatus={false} />}
    </Card>
  )
}
