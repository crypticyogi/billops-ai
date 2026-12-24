import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import {
  AgingChart,
  CurrencyTable,
  CustomerTable,
  InvoiceDetailView,
  InvoiceTable,
  TopCustomersTable,
} from '../components/billing.tsx'
import { LEVEL_NAMES, Message } from '../components/reminders.tsx'
import { buttonClass, Card, ErrorBox, Facts, inputClass, linkClass } from '../components/ui.tsx'
import type { RunSummary, ToolResult } from '../lib/agent.ts'
import { useAsOf } from '../lib/asOf.tsx'
import { isRunning, useAssistant, type Run } from '../lib/assistant.tsx'
import { formatMoney } from '../lib/format.ts'

const EXAMPLES = [
  'Which five customers owe us the most?',
  'How much is overdue in total?',
  'When do we send the second reminder?',
  'Draft a reminder for INV-00007',
]

export function AssistantPage() {
  const { asOf } = useAsOf()
  const { run, ask } = useAssistant()
  const [question, setQuestion] = useState('')
  const running = isRunning(run)

  return (
    <>
      <h1 className="text-2xl font-semibold">AI assistant</h1>
      <p className="mt-2 text-slate-700">
        Ask about invoices, customers or company rules, or ask for a reminder draft. The assistant
        cannot approve or send anything. It answers each question on its own and does not remember
        earlier ones.
      </p>
      <form
        className="mt-4 flex gap-2"
        onSubmit={(event) => {
          event.preventDefault()
          if (question.trim()) void ask(question.trim(), asOf)
        }}
      >
        <input
          aria-label="Question"
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          maxLength={500}
          className={`min-w-0 flex-1 ${inputClass}`}
        />
        <button className={buttonClass} disabled={running || !question.trim()}>
          Ask
        </button>
      </form>
      <div className="mt-3 flex flex-wrap gap-2">
        {EXAMPLES.map((example) => (
          <button
            key={example}
            onClick={() => setQuestion(example)}
            className="rounded-full border border-slate-300 px-3 py-1 text-sm text-slate-700 hover:bg-white"
          >
            {example}
          </button>
        ))}
      </div>
      {run && <RunView run={run} />}
    </>
  )
}

function RunView({ run }: { run: Run }) {
  const { summary, toolResults } = run
  const error = run.error ?? (summary?.status === 'failed' ? summary.error : undefined)
  return (
    <div className="mt-8">
      <h2 className="text-lg font-semibold">{run.question}</h2>
      <p className="text-sm text-slate-600">Data as of {run.asOf}</p>
      {toolResults.map((toolResult, index) => (
        <ToolResultView key={index} toolResult={toolResult} />
      ))}
      {isRunning(run) && <Waiting startedAt={run.startedAt} hasData={toolResults.length > 0} />}
      {error && <ErrorBox message={error} linkToStatus={run.error !== undefined} />}
      {summary?.status === 'completed' && (
        <Answer summary={summary} hasData={toolResults.length > 0} />
      )}
    </div>
  )
}

function Waiting({ startedAt, hasData }: { startedAt: number; hasData: boolean }) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [])
  const seconds = Math.max(0, Math.floor((now - startedAt) / 1000))

  return (
    <Card>
      <div className="flex items-center gap-3">
        <span className="size-3 animate-pulse rounded-full bg-blue-600" />
        <p role="status" className="font-medium">
          {hasData ? 'Step 2 of 2: Writing the answer' : 'Step 1 of 2: Choosing the right data'}
        </p>
        {/* Outside the status, so screen readers do not announce every second. */}
        <span className="ml-auto text-sm text-slate-600 tabular-nums">{seconds} s</span>
      </div>
      <p className="mt-2 text-sm text-slate-600">
        The local model usually needs one to two minutes. You can open other pages while you wait.
      </p>
    </Card>
  )
}

function Answer({ summary, hasData }: { summary: RunSummary; hasData: boolean }) {
  const amounts = summary.unverified_amounts ?? []
  const unverifiedSources = summary.unverified_sources ?? []
  const sources = summary.sources ?? []
  return (
    <Card title="Answer">
      {(amounts.length > 0 || unverifiedSources.length > 0) && (
        <div
          role="alert"
          className="mb-4 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950"
        >
          <strong>Check this answer.</strong>
          {amounts.length > 0 && (
            <p>These amounts are not in the data that was looked up: {amounts.join(', ')}</p>
          )}
          {unverifiedSources.length > 0 && (
            <p>These sources were not found by the search: {unverifiedSources.join(', ')}</p>
          )}
        </div>
      )}
      <p className="whitespace-pre-line">{summary.answer}</p>
      {sources.length > 0 && (
        <p className="mt-3 text-sm">
          <strong>Sources:</strong> {sources.join(', ')}
        </p>
      )}
      {!hasData && (
        <p className="mt-3 text-sm text-slate-600">
          The assistant did not look up any data for this answer.
        </p>
      )}
      <p className="mt-3 text-sm text-slate-600">
        Written by {summary.model} in {Math.round(summary.duration_ms / 1000)} s. The text can
        contain mistakes, so rely on the data above it.
      </p>
    </Card>
  )
}

function ToolResultView({ toolResult }: { toolResult: ToolResult }) {
  switch (toolResult.tool) {
    case 'get_billing_summary': {
      const summary = toolResult.result
      return (
        <Card title="Billing summary">
          <Facts
            items={[
              ['Outstanding', formatMoney(summary.outstanding_eur, 'EUR')],
              ['Overdue', formatMoney(summary.overdue_eur, 'EUR')],
              ['Open invoices', summary.open_invoices],
              ['Overdue invoices', summary.overdue_invoices],
            ]}
          />
          <div className="mt-6 space-y-6">
            <AgingChart aging={summary.aging} />
            <CurrencyTable balances={summary.by_currency} />
          </div>
        </Card>
      )
    }
    case 'get_top_customers_by_outstanding_balance': {
      const days = toolResult.result.min_days_overdue
      return (
        <Card
          title={`Top customers by outstanding balance${days > 0 ? `, at least ${days} days overdue` : ''}`}
        >
          <TopCustomersTable customers={toolResult.result.items} />
        </Card>
      )
    }
    case 'find_invoices': {
      const { items, total_count, total_outstanding_eur } = toolResult.result
      return (
        <Card title="Invoices">
          <p className="mb-2 text-sm text-slate-600">
            Showing {items.length} of {total_count}.{' '}
            {formatMoney(total_outstanding_eur, 'EUR')} outstanding in all {total_count}.
          </p>
          <InvoiceTable invoices={items} />
        </Card>
      )
    }
    case 'get_invoice':
      return (
        <Card title="Invoice">
          <InvoiceDetailView detail={toolResult.result} />
        </Card>
      )
    case 'find_customers': {
      const { items, total_count } = toolResult.result
      return (
        <Card title="Customers">
          <p className="mb-2 text-sm text-slate-600">
            Showing {items.length} of {total_count}.
          </p>
          <CustomerTable customers={items} />
        </Card>
      )
    }
    case 'draft_reminder': {
      const reminder = toolResult.result
      return (
        <Card title={`Draft: ${LEVEL_NAMES[reminder.level]} for ${reminder.invoice_number}`}>
          <Message {...reminder} />
          <p className="mt-3 text-sm">
            Nothing was sent.{' '}
            <Link to={`/approvals/${reminder.id}`} className={linkClass}>
              Review this draft
            </Link>
          </p>
        </Card>
      )
    }
    case 'search_policies':
      return (
        <Card title="Policy sections">
          {toolResult.result.sections.length === 0 && (
            <p className="text-sm text-slate-600">No policy covers this question.</p>
          )}
          <ul className="space-y-4">
            {toolResult.result.sections.map((section) => (
              <li key={section.source}>
                <h3 className="font-medium">
                  {section.source}: {section.policy_title}, {section.heading}
                </h3>
                <p className="mt-1 text-sm text-slate-700">{section.content}</p>
              </li>
            ))}
          </ul>
        </Card>
      )
  }
}
