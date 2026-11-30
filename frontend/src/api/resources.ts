import { apiClient } from './client'
import type { Evidence, ItemDetail, ItemQuery, LineItemSummary, OrganizationSuggestionResponse, PageResult, ProjectQuery, ProjectSummary } from '@/types/api'

export async function listItems(params: ItemQuery, signal?: AbortSignal): Promise<PageResult<LineItemSummary>> {
  return (await apiClient.get<PageResult<LineItemSummary>>('/items', { params, signal })).data
}
export async function getItem(itemId: number, signal?: AbortSignal): Promise<ItemDetail> {
  return (await apiClient.get<ItemDetail>(`/items/${itemId}`, { signal })).data
}
export async function listProjects(params: ProjectQuery, signal?: AbortSignal): Promise<PageResult<ProjectSummary>> {
  return (await apiClient.get<PageResult<ProjectSummary>>('/projects', { params, signal })).data
}
export async function suggestOrganizations(batchId: number, q: string, type?: string, limit = 20, signal?: AbortSignal): Promise<OrganizationSuggestionResponse> {
  return (await apiClient.get<OrganizationSuggestionResponse>('/organizations/suggest', { params: { batch_id: batchId, q, type, limit }, signal })).data
}
export async function getEvidence(fragmentId: number, signal?: AbortSignal): Promise<Evidence> {
  return (await apiClient.get<Evidence>(`/evidence/${fragmentId}`, { signal })).data
}
