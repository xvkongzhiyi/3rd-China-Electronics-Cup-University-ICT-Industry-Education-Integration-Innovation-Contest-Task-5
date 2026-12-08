import { apiClient } from './client'

export interface AskContext {
  batch_id: number
  plan: {
    intent: string
    subjects: string[]
    term: string | null
    start: string | null
    end: string | null
    limit: number
    order: 'amount' | 'count'
    supplier_kind: 'award' | 'product'
  }
}

export interface AskTable {
  title: string
  columns: { key: string; label: string; kind: 'text' | 'count' | 'money' }[]
  rows: Record<string, string | number | null>[]
  total: number
  chart: { label_key: string; value_key: string } | null
}

export interface AskResponse {
  batch_id: number
  status: 'answered' | 'clarify'
  message: string
  interpretation: string | null
  context: AskContext | null
  answer: {
    summary: string
    metric_definition: string
    tables: AskTable[]
    sources: { project_name: string; source_uuid: string; filename: string; evidence_id: number }[]
  } | null
  option_slot: number | null
  options: { id: number; name: string; kind: 'purchaser' | 'supplier' }[]
  suggestions: string[]
  planner: 'model' | 'rules' | 'rules_fallback' | 'confirmed' | 'mock'
  model_name: string | null
  elapsed_ms: number
}

export async function askQuestion(
  question: string,
  batchId: number,
  context: AskContext | null,
  pending: AskContext | null,
  selections: (number | null)[],
  signal: AbortSignal,
): Promise<AskResponse> {
  const response = await apiClient.post<AskResponse>('/ask', {
    question, batch_id: batchId, context, pending, selections,
  }, { signal, timeout: 40_000 })
  return response.data
}
