import { useQueryClient } from '@tanstack/react-query'
import { createContext, useContext, useState, type ReactNode } from 'react'
import { askAgent, type RunSummary, type ToolResult } from './agent.ts'
import { ApiError } from './api.ts'
import { useRole } from './role.tsx'

export type Run = {
  question: string
  asOf: string
  startedAt: number
  toolResults: ToolResult[]
  summary?: RunSummary // set when the backend has finished
  error?: string // set when the connection failed
}

type Assistant = { run: Run | null; ask: (question: string, asOf: string) => Promise<void> }

const AssistantContext = createContext<Assistant>({ run: null, ask: async () => {} })

export const isRunning = (run: Run | null) => run !== null && !run.summary && !run.error

/** Holds the current question above the pages, so it continues when the user switches page. */
export function AssistantProvider({ children }: { children: ReactNode }) {
  const [run, setRun] = useState<Run | null>(null)
  const { role } = useRole()
  const queryClient = useQueryClient()

  async function ask(question: string, asOf: string) {
    if (isRunning(run)) return
    let current: Run = { question, asOf, startedAt: Date.now(), toolResults: [] }
    const update = (change: Partial<Run>) => {
      current = { ...current, ...change }
      setRun(current)
    }
    update({})
    try {
      for await (const { event, data } of askAgent(question, asOf, role)) {
        if (event === 'tool_result') {
          update({ toolResults: [...current.toolResults, data] })
          // A new draft has to appear in the lists on other pages.
          if (data.tool === 'draft_reminder') void queryClient.invalidateQueries()
        }
        if (event === 'done') update({ summary: data })
      }
    } catch (error) {
      update({ error: error instanceof ApiError ? error.message : 'Unexpected reply.' })
    }
  }

  return <AssistantContext value={{ run, ask }}>{children}</AssistantContext>
}

export const useAssistant = () => useContext(AssistantContext)
