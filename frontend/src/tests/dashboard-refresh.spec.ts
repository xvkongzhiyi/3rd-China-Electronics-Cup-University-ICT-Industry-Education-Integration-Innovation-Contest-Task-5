import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { mount, flushPromises } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import ElementPlus from 'element-plus'
import DashboardView from '@/views/DashboardView.vue'
import QualityView from '@/views/QualityView.vue'
import { useBatchStore } from '@/stores/batch'
import { useJobStore } from '@/stores/job'

const mocks = vi.hoisted(() => ({ getBatchQuality: vi.fn() }))
vi.mock('@/api/batches', () => ({
  getBatchQuality: mocks.getBatchQuality,
  listBatches: vi.fn(async () => [{ id: 1, name: '测试批次', batch_type: 'user', status: 'processing', is_active: true }]),
  activateBatch: vi.fn(),
}))

const quality = {
  batch_id: 1, notices: 10, attachments: 0, parsed: 10, failed: 0,
  review_required: 0, line_items: 20, purchasers: null, suppliers: null, bidders: null,
  ocr_pages: 0, model_calls: 10, cache_hits: 0, missing_fields: [], file_formats: [],
}

describe('dashboard automatic refresh', () => {
  beforeEach(() => { vi.useFakeTimers(); mocks.getBatchQuality.mockReset(); mocks.getBatchQuality.mockResolvedValue(quality) })
  afterEach(() => vi.useRealTimers())

  it('refreshes statistics every 20 seconds and immediately when the active job completes', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    const batches = useBatchStore()
    batches.batches = [{ id: 1, name: '测试批次', batch_type: 'user', status: 'processing', is_active: true, is_hidden: false }]
    batches.activeBatchId = 1
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: DashboardView }] })
    await router.push('/')
    await router.isReady()
    const wrapper = mount(DashboardView, { global: { plugins: [pinia, router, ElementPlus] } })
    await flushPromises()
    expect(mocks.getBatchQuality).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(20_000)
    await flushPromises()
    expect(mocks.getBatchQuality).toHaveBeenCalledTimes(2)

    useJobStore().currentJob = {
      id: 7, batch_id: 1, status: 'completed', total: 10, processed: 10, failed: 0,
      current_stage: 'completed', import_completed_at: '2026-10-18T00:00:00Z',
      started_at: '2026-10-18T00:00:01Z', finished_at: '2026-10-18T00:01:00Z', error: null,
    }
    await flushPromises()
    expect(mocks.getBatchQuality).toHaveBeenCalledTimes(3)
    expect(wrapper.text()).toContain('导入完成至任务结束')
    wrapper.unmount()
  })

  it('keeps the quality page current while processing without reloading the document', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    const batches = useBatchStore()
    batches.batches = [{ id: 1, name: '测试批次', batch_type: 'user', status: 'processing', is_active: true, is_hidden: false }]
    batches.activeBatchId = 1
    const wrapper = mount(QualityView, { global: { plugins: [pinia, ElementPlus] } })
    await flushPromises()
    expect(mocks.getBatchQuality).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(20_000)
    await flushPromises()
    expect(mocks.getBatchQuality).toHaveBeenCalledTimes(2)
    expect(wrapper.text()).toContain('结构化标的')
    wrapper.unmount()
  })
})
