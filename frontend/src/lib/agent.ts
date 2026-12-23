import {
  ApiError,
  request,
  type BillingSummary,
  type CustomerPage,
  type InvoiceDetail,
  type InvoicePage,
  type TopCustomers,
} from './api.ts'

export type PolicySearchResult = {
  query: string
  sections: { source: string; policy_title: string; heading: string; content: string }[]
}

export type ToolResult =
  | { tool: 'get_billing_summary'; result: BillingSummary }
  | { tool: 'get_top_customers_by_outstanding_balance'; result: TopCustomers }
  | { tool: 'find_invoices'; result: InvoicePage }
  | { tool: 'get_invoice'; result: InvoiceDetail }
  | { tool: 'find_customers'; result: CustomerPage }
  | { tool: 'search_policies'; result: PolicySearchResult }

export type RunSummary = {
  id: string
  status: 'completed' | 'failed'
  model: string
  answer: string | null
  error: string | null
  unverified_amounts: string[] | null
  sources: string[] | null
  unverified_sources: string[] | null
  duration_ms: number
}

export type AgentEvent =
  | { event: 'tool_result'; data: ToolResult }
  | { event: 'done'; data: RunSummary }

/**
 * Ask a question and receive events as they arrive: the data first, then the answer.
 *
 * The browser's EventSource only supports GET, so the stream is read by hand. Events
 * are separated by an empty line, but a network chunk can end in the middle of one.
 */
export async function* askAgent(question: string, asOf: string): AsyncGenerator<AgentEvent> {
  const response = await request('/api/agent/runs/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question, as_of: asOf }),
  })
  const reader = response.body!.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    // Both a network error and an early end mean that the answer will not come.
    const { done, value } = await reader.read().catch(() => ({ done: true, value: undefined }))
    if (done) throw new ApiError('The connection was lost before the answer was complete.')

    buffer += decoder.decode(value, { stream: true })
    const blocks = buffer.split('\n\n')
    buffer = blocks.pop()! // incomplete, wait for the next chunk
    for (const block of blocks) {
      const event = parseEvent(block)
      yield event
      if (event.event === 'done') return
    }
  }
}

function parseEvent(block: string): AgentEvent {
  const fields = new Map(
    block.split('\n').map((line) => {
      const colon = line.indexOf(': ')
      return [line.slice(0, colon), line.slice(colon + 2)]
    }),
  )
  return { event: fields.get('event'), data: JSON.parse(fields.get('data')!) } as AgentEvent
}
