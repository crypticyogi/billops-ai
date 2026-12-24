import { useQuery, type UseQueryOptions } from '@tanstack/react-query'

// These types mirror backend/app/schemas.py. Money is always text, so it is never
// rounded by a JavaScript number.
export type PaymentStatus = 'unpaid' | 'partially_paid' | 'paid'

export type InvoiceSummary = {
  invoice_number: string
  customer_number: string
  customer_name: string
  status: 'draft' | 'issued' | 'void'
  payment_status: PaymentStatus | null
  issue_date: string
  due_date: string
  days_overdue: number
  currency: string
  total_amount: string
  paid_amount: string
  outstanding_amount: string
  outstanding_eur: string
}

export type InvoicePage = {
  as_of: string
  total_count: number
  total_outstanding_eur: string
  items: InvoiceSummary[]
}

export type InvoiceDetail = {
  as_of: string
  invoice: InvoiceSummary
  net_amount: string
  tax_amount: string
  lines: {
    line_number: number
    description: string
    quantity: string
    unit_price: string
    net_amount: string
  }[]
  payments: {
    payment_date: string
    amount: string
    status: 'pending' | 'completed' | 'failed'
  }[]
}

export type CustomerBalance = {
  customer_number: string
  name: string
  country: string
  open_invoices: number
  overdue_invoices: number
  outstanding_eur: string
  overdue_eur: string
}

export type CustomerPage = { as_of: string; total_count: number; items: CustomerBalance[] }

export type CurrencyBalance = {
  currency: string
  outstanding_amount: string
  outstanding_eur: string
}

export type CustomerDetail = {
  as_of: string
  customer: CustomerBalance
  email: string
  by_currency: CurrencyBalance[]
}

export type TopCustomers = {
  as_of: string
  min_days_overdue: number
  items: {
    customer_number: string
    name: string
    invoice_count: number
    outstanding_eur: string
    max_days_overdue: number
  }[]
}

export type AgingBucket = {
  bucket: 'not_due' | '1-30' | '31-60' | '61-90' | 'over_90'
  invoice_count: number
  outstanding_eur: string
}

export type BillingSummary = {
  as_of: string
  open_invoices: number
  overdue_invoices: number
  outstanding_eur: string
  overdue_eur: string
  by_currency: CurrencyBalance[]
  aging: AgingBucket[]
}

export type Role = 'clerk' | 'team_lead'
export type ReminderStatus = 'pending' | 'approved' | 'rejected' | 'outdated'

export type Reminder = {
  id: string
  created_at: string
  invoice_number: string
  customer_number: string
  customer_name: string
  level: 'first' | 'second' | 'final'
  status: ReminderStatus
  as_of: string
  currency: string
  outstanding_amount: string
  recipient: string
  subject: string
  body: string
  content_hash: string
  agent_run_id: string | null
  allowed_roles: Role[]
}

export type ReminderPage = { total_count: number; items: Reminder[] }

export type ReminderDetail = {
  reminder: Reminder
  history: {
    created_at: string
    action: 'created' | 'approved' | 'rejected' | 'outdated'
    role: Role
    as_of: string
    details: { reason?: string; manual_confirmation?: string; drafted_by?: 'assistant' | 'user' }
  }[]
}

export type OutboxPage = {
  total_count: number
  items: {
    reminder_id: string
    created_at: string
    recipient: string
    subject: string
    body: string
  }[]
}

/** An error with a message that can be shown to the user. */
export class ApiError extends Error {
  status: number | undefined // undefined: no reply at all

  constructor(message: string, status?: number) {
    super(message)
    this.status = status
  }
}

/** Like fetch, but every failure becomes an ApiError with a readable message. */
export async function request(url: string, init?: RequestInit): Promise<Response> {
  let response: Response
  try {
    response = await fetch(url, init)
  } catch {
    throw new ApiError('The backend is not reachable.')
  }
  if (response.ok) return response

  const body: unknown = await response.json().catch(() => null)
  const detail = typeof body === 'object' && body && 'detail' in body ? body.detail : undefined
  // Our own errors carry a text. FastAPI's validation errors carry a list instead.
  if (typeof detail === 'string') throw new ApiError(detail, response.status)
  if (response.status === 422) throw new ApiError('The request is not valid.', 422)
  // The dev proxy also replies with 500 when the backend is stopped.
  throw new ApiError('The backend is not reachable or has a problem.', response.status)
}

/** Send data to the backend, together with the chosen demo role. */
export function post(url: string, role: Role, body: object): Promise<Response> {
  return request(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Demo-Role': role },
    body: JSON.stringify(body),
  })
}

type Params = Record<string, string | number | undefined>

/** Load data from the backend. Empty parameters are left out. */
export function useApi<T>(
  path: string,
  params: Params,
  options?: Pick<UseQueryOptions<T>, 'placeholderData'>,
) {
  const query = new URLSearchParams()
  for (const [name, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') query.set(name, String(value))
  }
  const url = `${path}?${query}`
  return useQuery<T>({
    queryKey: [url],
    queryFn: async ({ signal }) => (await request(url, { signal })).json(),
    ...options,
  })
}
