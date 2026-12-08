import { apiClient } from './client'
import type { AnalyticsResponse, CoBiddersData, CommonPurchaser, FrequentBiddersData, JointBidsData, MultiSupplierRequest, TopSuppliersData } from '@/types/api'

export async function getTopSuppliers(orgId: number, batchId: number, limit = 5, signal?: AbortSignal): Promise<AnalyticsResponse<TopSuppliersData>> {
  return (await apiClient.get(`/analytics/purchasers/${orgId}/top-suppliers`, { params: { batch_id: batchId, limit }, signal })).data
}
export async function getFrequentBidders(orgId: number, batchId: number, limit = 5, comboLimit = 5, signal?: AbortSignal): Promise<AnalyticsResponse<FrequentBiddersData>> {
  return (await apiClient.get(`/analytics/purchasers/${orgId}/frequent-bidders`, { params: { batch_id: batchId, limit, combo_limit: comboLimit }, signal })).data
}
export async function getCoBidders(orgId: number, batchId: number, limit = 5, signal?: AbortSignal): Promise<AnalyticsResponse<CoBiddersData>> {
  return (await apiClient.get(`/analytics/suppliers/${orgId}/co-bidders`, { params: { batch_id: batchId, limit }, signal })).data
}
export async function getCommonPurchasers(request: MultiSupplierRequest, signal?: AbortSignal): Promise<AnalyticsResponse<CommonPurchaser[]>> {
  return (await apiClient.post('/analytics/common-purchasers', request, { signal })).data
}
export async function getJointBids(request: MultiSupplierRequest, signal?: AbortSignal): Promise<AnalyticsResponse<JointBidsData>> {
  return (await apiClient.post('/analytics/joint-bids', request, { signal })).data
}
