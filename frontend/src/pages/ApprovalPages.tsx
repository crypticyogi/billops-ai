import { keepPreviousData, useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { PAGE_SIZE, Pager, SelectFilter, useFilters } from '../components/filters.tsx'
import { LEVEL_NAMES, Message, ReminderBadge, ReminderTable } from '../components/reminders.tsx'
import { buttonClass, Card, ErrorBox, Facts, inputClass, linkClass, Loaded } from '../components/ui.tsx'
import {
  post,
  useApi,
  type OutboxPage as Outbox,
  type Reminder,
  type ReminderDetail,
  type ReminderPage,
} from '../lib/api.ts'
import { useAsOf } from '../lib/asOf.tsx'
import { formatMoney } from '../lib/format.ts'
import { ROLE_NAMES, useRole } from '../lib/role.tsx'

const STATUS_OPTIONS: [string, string][] = [
  ['', 'Waiting for approval'],
  ['approved', 'Approved'],
  ['rejected', 'Rejected'],
  ['outdated', 'Outdated'],
  ['all', 'All'],
]

const ACTIONS = {
  created: 'Draft created',
  approved: 'Approved',
  rejected: 'Rejected',
  outdated: 'Marked as outdated',
}

const localTime = (timestamp: string) => new Date(timestamp).toLocaleString()

export function ApprovalsPage() {
  const filters = useFilters()
  const status = filters.get('status')
  const query = useApi<ReminderPage>(
    '/api/reminders',
    {
      status: status === 'all' ? '' : status || 'pending',
      limit: PAGE_SIZE,
      offset: (filters.page - 1) * PAGE_SIZE,
    },
    { placeholderData: keepPreviousData },
  )
  return (
    <>
      <h1 className="text-2xl font-semibold">Approvals</h1>
      <p className="mt-2 text-slate-700">
        Reminders only reach the outbox after a person has approved them. To create a draft, open an
        overdue invoice or ask the assistant.
      </p>
      <Card>
        <div className="mb-4">
          <SelectFilter
            label="Status"
            value={status}
            options={STATUS_OPTIONS}
            onChange={(value) => filters.set('status', value)}
          />
        </div>
        <Loaded query={query}>
          {(data) => (
            <>
              <ReminderTable reminders={data.items} />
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

export function ApprovalPage() {
  const id = useParams().id!
  const query = useApi<ReminderDetail>(`/api/reminders/${encodeURIComponent(id)}`, {})
  return (
    <>
      <Link to="/approvals" className={`text-sm ${linkClass}`}>
        All approvals
      </Link>
      <Loaded query={query}>
        {({ reminder, history }) => (
          <>
            <h1 className="text-2xl font-semibold">
              {LEVEL_NAMES[reminder.level]} for {reminder.invoice_number}
            </h1>
            <Card>
              <Facts
                items={[
                  ['Status', <ReminderBadge status={reminder.status} />],
                  [
                    'Invoice',
                    <Link to={`/invoices/${reminder.invoice_number}`} className={linkClass}>
                      {reminder.invoice_number}
                    </Link>,
                  ],
                  ['Open amount', formatMoney(reminder.outstanding_amount, reminder.currency)],
                  ['Data as of', reminder.as_of],
                ]}
              />
            </Card>
            <Card title="Message">
              <Message {...reminder} />
            </Card>
            {/* The key clears the checkbox and the reason when another reminder is opened. */}
            <Decision key={reminder.id} reminder={reminder} />
            <Card title="Audit log">
              <ol className="space-y-3 text-sm">
                {history.map((entry, index) => (
                  <li key={index}>
                    <strong>{ACTIONS[entry.action]}</strong> by {ROLE_NAMES[entry.role]}
                    {entry.details.drafted_by === 'assistant' && ' through the assistant'},{' '}
                    {localTime(entry.created_at)} (data as of {entry.as_of})
                    {entry.details.reason && <p>Reason: {entry.details.reason}</p>}
                    {entry.details.manual_confirmation && (
                      <p>{entry.details.manual_confirmation}</p>
                    )}
                  </li>
                ))}
              </ol>
            </Card>
          </>
        )}
      </Loaded>
    </>
  )
}

function Decision({ reminder }: { reminder: Reminder }) {
  const { asOf } = useAsOf()
  const { role } = useRole()
  const queryClient = useQueryClient()
  const [confirmed, setConfirmed] = useState(false)
  const [reason, setReason] = useState('')
  const decide = useMutation({
    mutationFn: (action: 'approve' | 'reject') =>
      post(`/api/reminders/${reminder.id}/${action}`, role, {
        as_of: asOf,
        ...(action === 'approve'
          ? { content_hash: reminder.content_hash, no_dispute_or_payment_plan: confirmed }
          : { reason }),
      }),
    // Also after an error: a refused approval can make the draft outdated.
    onSettled: () => queryClient.invalidateQueries(),
  })
  // The backend decides which roles are allowed. This only avoids a useless click.
  const allowed = reminder.allowed_roles.includes(role)
  const error = decide.error && <ErrorBox message={decide.error.message} linkToStatus={false} />
  if (reminder.status !== 'pending') return error

  return (
    <Card title="Decision">
      {!allowed && (
        <p className="mb-4 text-sm text-amber-900">
          Only this role can decide: {reminder.allowed_roles.map((r) => ROLE_NAMES[r]).join(', ')}.
        </p>
      )}
      <label className="flex items-start gap-2 text-sm">
        <input
          type="checkbox"
          className="mt-1"
          checked={confirmed}
          onChange={(event) => setConfirmed(event.target.checked)}
        />
        <span>
          <strong>Manual check:</strong> I confirm that this invoice has no active dispute or payment
          plan. The database does not contain this information, so the system cannot check it.
        </span>
      </label>
      <button
        className={`mt-3 ${buttonClass}`}
        disabled={!allowed || !confirmed || decide.isPending}
        onClick={() => decide.mutate('approve')}
      >
        Approve
      </button>
      <form
        className="mt-6 flex flex-wrap items-end gap-2 border-t border-slate-200 pt-4"
        onSubmit={(event) => {
          event.preventDefault()
          decide.mutate('reject')
        }}
      >
        <label className="min-w-0 flex-1 text-sm text-slate-600">
          Reason for rejecting
          <input
            value={reason}
            maxLength={500}
            onChange={(event) => setReason(event.target.value)}
            className={`mt-1 block w-full text-slate-900 ${inputClass}`}
          />
        </label>
        <button
          className="rounded-md border border-red-300 px-4 py-1.5 text-sm font-medium text-red-800 disabled:cursor-not-allowed disabled:border-slate-300 disabled:text-slate-400"
          disabled={!allowed || !reason.trim() || decide.isPending}
        >
          Reject
        </button>
      </form>
      {error}
    </Card>
  )
}

export function OutboxPage() {
  const filters = useFilters()
  const query = useApi<Outbox>(
    '/api/outbox',
    { limit: PAGE_SIZE, offset: (filters.page - 1) * PAGE_SIZE },
    { placeholderData: keepPreviousData },
  )
  return (
    <>
      <h1 className="text-2xl font-semibold">Outbox</h1>
      <p className="mt-2 text-slate-700">
        This is a simulation. Approved reminders are stored here, and no email is ever sent.
      </p>
      <Loaded query={query}>
        {(data) => (
          <>
            {data.items.length === 0 && <p className="mt-6 text-slate-600">The outbox is empty.</p>}
            {data.items.map((message) => (
              <Card key={message.reminder_id}>
                <p className="mb-3 text-sm text-slate-600">
                  {localTime(message.created_at)},{' '}
                  <Link to={`/approvals/${message.reminder_id}`} className={linkClass}>
                    show approval
                  </Link>
                </p>
                <Message {...message} />
              </Card>
            ))}
            <Pager
              page={filters.page}
              totalCount={data.total_count}
              onChange={(page) => filters.set('page', page)}
            />
          </>
        )}
      </Loaded>
    </>
  )
}
