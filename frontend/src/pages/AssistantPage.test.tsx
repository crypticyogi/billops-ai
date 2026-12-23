import { cleanup, fireEvent, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { renderApp } from '../test/renderApp.tsx'

const encoder = new TextEncoder()
const sse = (event: string, data: unknown) => `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`

const TOP_CUSTOMERS = sse('tool_result', {
  tool: 'get_top_customers_by_outstanding_balance',
  arguments: {},
  result: {
    as_of: '2026-12-15',
    min_days_overdue: 0,
    items: [
      {
        customer_number: 'C-0032',
        name: 'Müller Textiles GmbH',
        invoice_count: 7,
        outstanding_eur: '108494.25',
        max_days_overdue: 342,
      },
    ],
  },
})

const done = (change: object = {}) =>
  sse('done', {
    id: '1',
    status: 'completed',
    model: 'fake',
    answer: 'Müller owes the most.',
    error: null,
    unverified_amounts: [],
    sources: [],
    unverified_sources: [],
    duration_ms: 61000,
    ...change,
  })

/** Ask a question. The returned stream decides what the simulated backend sends, and when. */
async function ask() {
  let stream!: ReadableStreamDefaultController<Uint8Array>
  const body = new ReadableStream<Uint8Array>({ start: (controller) => void (stream = controller) })
  const fetchMock = vi.fn<typeof fetch>(async (url) =>
    url === '/api/agent/runs/stream' ? new Response(body) : Response.json({}, { status: 404 }),
  )
  renderApp('/assistant', fetchMock)
  submit()
  await screen.findByText(/Step 1 of 2/)
  return { fetchMock, stream, send: (text: string) => stream.enqueue(encoder.encode(text)) }
}

function submit() {
  fireEvent.change(screen.getByLabelText('Question'), { target: { value: 'Who owes the most?' } })
  fireEvent.click(screen.getByText('Ask'))
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

test('shows the data first and the answer afterwards', async () => {
  const { fetchMock, send } = await ask()
  expect(JSON.parse(fetchMock.mock.calls[0][1]!.body as string)).toEqual({
    question: 'Who owes the most?',
    as_of: '2026-12-15',
  })
  expect(screen.getByText('Ask')).toHaveProperty('disabled', true)

  send(TOP_CUSTOMERS)
  await screen.findByText('108,494.25 EUR')
  expect(screen.getByText(/Step 2 of 2/)).toBeTruthy()
  expect(screen.queryByText('Answer')).toBeNull()

  send(done())
  await screen.findByText('Müller owes the most.')
  expect(screen.queryByText(/Step 2 of 2/)).toBeNull()
  expect(screen.queryByRole('alert')).toBeNull()
  expect(screen.getByText('Ask')).toHaveProperty('disabled', false)
})

test('reads events that are split anywhere, even inside a letter', async () => {
  const { stream } = await ask()
  for (const byte of encoder.encode(TOP_CUSTOMERS + done())) stream.enqueue(new Uint8Array([byte]))
  await screen.findByText('Müller owes the most.')
  expect(screen.getByText('Müller Textiles GmbH')).toBeTruthy()
})

test('shows policy sections and sources', async () => {
  const { send } = await ask()
  const section = {
    source: 'POL-03 §1',
    policy_title: 'Late fees',
    heading: 'Fixed late fee',
    content: 'A fixed late fee of 40 EUR may be charged.',
  }
  send(
    sse('tool_result', {
      tool: 'search_policies',
      arguments: {},
      result: { query: 'fee', sections: [section] },
    }) + done({ sources: ['POL-03 §1'] }),
  )
  expect((await screen.findByText('Sources:')).parentElement!.textContent).toContain('POL-03 §1')
  expect(screen.getByText(section.content)).toBeTruthy()
})

test('warns about unverified amounts and sources', async () => {
  const { send } = await ask()
  send(TOP_CUSTOMERS + done({ unverified_amounts: ['999.99'], unverified_sources: ['POL-77'] }))
  const warning = (await screen.findByRole('alert')).textContent
  expect(warning).toContain('999.99')
  expect(warning).toContain('POL-77')
})

test('says when no data was looked up', async () => {
  const { send } = await ask()
  send(done())
  await screen.findByText(/did not look up any data/)
})

test('a failed run shows the reason and keeps the data', async () => {
  const { send } = await ask()
  send(TOP_CUSTOMERS + done({ status: 'failed', answer: null, error: 'The model took too long.' }))
  expect((await screen.findByRole('alert')).textContent).toContain('The model took too long.')
  expect(screen.getByText('108,494.25 EUR')).toBeTruthy()
  expect(screen.queryByText('Answer')).toBeNull()
})

test.each([
  ['ends early', (s: ReadableStreamDefaultController) => s.close()],
  ['breaks', (s: ReadableStreamDefaultController) => s.error(new TypeError('network error'))],
])('shows an error when the stream %s, and allows a new question', async (_, fail) => {
  const { send, stream } = await ask()
  send(TOP_CUSTOMERS)
  await screen.findByText('108,494.25 EUR')
  fail(stream)
  expect((await screen.findByRole('alert')).textContent).toContain('connection was lost')
  expect(screen.getByText('108,494.25 EUR')).toBeTruthy()
  expect(screen.getByText('Ask')).toHaveProperty('disabled', false)
})

test('shows an error when the backend is stopped', async () => {
  renderApp('/assistant', async () => new Response('', { status: 500 }))
  submit()
  expect((await screen.findByRole('alert')).textContent).toContain('backend is not reachable')
})

test('the run continues while another page is open', async () => {
  const { send } = await ask()
  fireEvent.click(screen.getByText('Reports'))
  expect(screen.queryByText(/Step 1 of 2/)).toBeNull()
  send(TOP_CUSTOMERS + done())
  fireEvent.click(screen.getByText('Assistant'))
  await screen.findByText('Müller owes the most.')
})
