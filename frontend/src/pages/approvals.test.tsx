import { cleanup, fireEvent, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import type { Reminder, ReminderDetail } from '../lib/api.ts'
import { renderApp } from '../test/renderApp.tsx'

const REMINDER: Reminder = {
  id: 'r1',
  created_at: '2026-12-24T10:00:00Z',
  invoice_number: 'INV-00007',
  customer_number: 'C-0032',
  customer_name: 'Granite Textiles GmbH',
  level: 'final',
  status: 'pending',
  as_of: '2026-12-15',
  currency: 'EUR',
  outstanding_amount: '4500.00',
  recipient: 'billing@granite.example',
  subject: 'Final notice for invoice INV-00007',
  body: 'Please pay <b>now</b>.',
  content_hash: 'abc',
  agent_run_id: null,
  allowed_roles: ['team_lead'],
}

/** A small simulated backend with one reminder. `decide` answers approve and reject. */
function backend(reminder: Reminder, decide: () => Response) {
  const detail: ReminderDetail = {
    reminder,
    history: [
      {
        created_at: reminder.created_at,
        action: 'created',
        role: 'clerk',
        as_of: reminder.as_of,
        details: { drafted_by: 'assistant' },
      },
    ],
  }
  const posts: { url: string; role: string; body: unknown }[] = []
  const fetchMock: typeof fetch = async (input, init) => {
    const url = String(input)
    if (init?.method === 'POST') {
      const headers = init.headers as Record<string, string>
      posts.push({ url, role: headers['X-Demo-Role'], body: JSON.parse(init.body as string) })
      return decide()
    }
    if (url.startsWith('/api/reminders?')) {
      return Response.json({ total_count: 1, items: [detail.reminder] })
    }
    return Response.json(detail)
  }
  return { detail, posts, fetchMock }
}

const button = (name: string) => screen.getByRole('button', { name })
const chooseTeamLead = () =>
  fireEvent.change(screen.getByLabelText('Demo role'), { target: { value: 'team_lead' } })

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

test('approval needs the right role and the manual check', async () => {
  const { detail, posts, fetchMock } = backend(REMINDER, () => {
    detail.reminder = { ...REMINDER, status: 'approved' }
    return Response.json(detail.reminder)
  })
  renderApp('/approvals/r1', fetchMock)
  await screen.findByText('Please pay <b>now</b>.') // shown as text, not as HTML
  expect(screen.getByText(/through the assistant/)).toBeTruthy()

  fireEvent.click(screen.getByRole('checkbox'))
  expect(button('Approve')).toHaveProperty('disabled', true)
  expect(screen.getByText(/Only this role can decide: Team lead/)).toBeTruthy()

  chooseTeamLead()
  fireEvent.click(screen.getByRole('checkbox'))
  expect(button('Approve')).toHaveProperty('disabled', true)
  fireEvent.click(screen.getByRole('checkbox'))
  fireEvent.click(button('Approve'))

  await screen.findByText('Approved')
  expect(posts).toEqual([
    {
      url: '/api/reminders/r1/approve',
      role: 'team_lead',
      body: { as_of: '2026-12-15', content_hash: 'abc', no_dispute_or_payment_plan: true },
    },
  ])
  expect(screen.queryByRole('button', { name: 'Approve' })).toBeNull()
})

test('a refused approval shows the reason and the new state', async () => {
  const { detail, fetchMock } = backend(REMINDER, () => {
    detail.reminder = { ...REMINDER, status: 'outdated' }
    return Response.json({ detail: 'The outstanding balance has changed.' }, { status: 409 })
  })
  renderApp('/approvals/r1', fetchMock)
  await screen.findByRole('checkbox')
  chooseTeamLead()
  fireEvent.click(screen.getByRole('checkbox'))
  fireEvent.click(button('Approve'))
  await screen.findByText('Outdated')
  expect(screen.getByRole('alert').textContent).toContain('balance has changed')
})

test('rejecting needs a reason', async () => {
  const { posts, fetchMock } = backend(REMINDER, () => Response.json(REMINDER))
  renderApp('/approvals/r1', fetchMock)
  await screen.findByRole('checkbox')
  chooseTeamLead()
  expect(button('Reject')).toHaveProperty('disabled', true)
  fireEvent.change(screen.getByLabelText('Reason for rejecting'), { target: { value: 'Paid' } })
  fireEvent.click(button('Reject'))
  await waitFor(() => expect(posts).toHaveLength(1))
  expect(posts[0].body).toEqual({ as_of: '2026-12-15', reason: 'Paid' })
})

test('the list shows waiting reminders by default', async () => {
  const { fetchMock } = backend(REMINDER, () => Response.json({}))
  const spy = vi.fn(fetchMock)
  renderApp('/approvals', spy)
  await screen.findByText('Final notice for INV-00007')
  expect(String(spy.mock.calls[0][0])).toContain('status=pending')
})

test('the outbox says that it is a simulation', async () => {
  renderApp('/outbox', async () => Response.json({ total_count: 0, items: [] }))
  await screen.findByText('The outbox is empty.')
  expect(screen.getByText(/no email is ever sent/)).toBeTruthy()
})
