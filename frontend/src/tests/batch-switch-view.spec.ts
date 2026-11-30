import { nextTick } from 'vue'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { mount, flushPromises } from '@vue/test-utils'
import ElementPlus from 'element-plus'
import { describe, expect, it, vi } from 'vitest'
import ItemListView from '@/views/ItemListView.vue'
import { useBatchStore } from '@/stores/batch'
import { items } from '@/mocks/fixtures/data'

let resolveSecond: ((value: unknown) => void) | undefined
const listItems = vi.hoisted(() => vi.fn())
vi.mock('@/api/resources', () => ({
  listItems,
  getItem: vi.fn(),
  getEvidence: vi.fn(),
}))

describe('batch-scoped local query state', () => {
  it('clears old rows immediately when the batch changes', async () => {
    listItems.mockReset()
    listItems.mockResolvedValueOnce({ batch_id: 1, page: 1, size: 20, total: 1, items: [items[0]] })
    listItems.mockImplementationOnce(() => new Promise((resolve) => { resolveSecond = resolve }))
    const pinia = createPinia(); setActivePinia(pinia)
    const store = useBatchStore(); store.batches = [{ id: 1, name: 'A', batch_type: 'baseline', status: 'completed', is_active: true, is_hidden: false }, { id: 2, name: 'B', batch_type: 'evaluation', status: 'completed', is_active: false, is_hidden: false }]; store.activeBatchId = 1
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: ItemListView }] }); await router.push('/'); await router.isReady()
    const wrapper = mount(ItemListView, { global: { plugins: [pinia, router, ElementPlus] } })
    await flushPromises(); expect(wrapper.text()).toContain('计算设备与服务 1')
    store.activeBatchId = 2; await nextTick()
    expect(wrapper.text()).not.toContain('计算设备与服务 1')
    resolveSecond?.({ batch_id: 2, page: 1, size: 20, total: 0, items: [] })
    await flushPromises(); wrapper.unmount()
  })
})
