import { createPinia } from 'pinia'
import { flushPromises, mount } from '@vue/test-utils'
import ElementPlus from 'element-plus'
import { createMemoryHistory, createRouter } from 'vue-router'
import { describe, expect, it } from 'vitest'
import { routes } from '@/router'
import AppLayout from '@/layouts/AppLayout.vue'
import { useBatchStore } from '@/stores/batch'
import DataSearchView from '@/views/DataSearchView.vue'
import RelationshipInsightsView from '@/views/RelationshipInsightsView.vue'

function makeRouter() {
  return createRouter({ history: createMemoryHistory(), routes })
}

describe('redesigned navigation and compatibility', () => {
  it('exposes the five primary modules and the development mock badge', async () => {
    const router = makeRouter()
    await router.push('/')
    await router.isReady()
    const wrapper = mount(AppLayout, { global: { plugins: [createPinia(), router, ElementPlus], stubs: { RouterView: true } } })
    for (const label of ['工作台', '数据接入', '数据检索', '智能问数', '关系洞察', '运行质量']) expect(wrapper.text()).toContain(label)
    expect(wrapper.text()).toContain('演示数据')
    wrapper.unmount()
  }, 10_000)

  it('reloads server batches when the authenticated layout mounts after login', async () => {
    const router = makeRouter()
    await router.push('/')
    await router.isReady()
    const pinia = createPinia()
    const wrapper = mount(AppLayout, { global: { plugins: [pinia, router, ElementPlus], stubs: { RouterView: true } } })
    await flushPromises()
    expect(useBatchStore(pinia).batches.length).toBeGreaterThan(0)
    wrapper.unmount()
  })

  it.each([
    ['/batches', '/data-access'],
    ['/projects', '/data-search?tab=projects'],
    ['/items', '/data-search?tab=items'],
    ['/analytics/top-suppliers', '/relationship-insights?scene=top-suppliers'],
    ['/analytics/frequent-bidders', '/relationship-insights?scene=frequent-bidders'],
    ['/analytics/co-bidders', '/relationship-insights?scene=co-bidders'],
    ['/analytics/common-purchasers', '/relationship-insights?scene=common-purchasers'],
    ['/analytics/joint-bids', '/relationship-insights?scene=joint-bids'],
  ])('redirects legacy route %s to %s', async (legacy, expected) => {
    const router = makeRouter()
    await router.push(legacy)
    await router.isReady()
    expect(router.currentRoute.value.fullPath).toBe(expected)
  })

  it('keeps the data search tab in the URL', async () => {
    const router = makeRouter()
    await router.push('/data-search?tab=projects')
    await router.isReady()
    const wrapper = mount(DataSearchView, { global: { plugins: [createPinia(), router, ElementPlus], stubs: { ProjectListView: true, ItemListView: true } } })
    await wrapper.findAll('.el-tabs__item')[1]!.trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.query.tab).toBe('items')
    wrapper.unmount()
  })

  it('keeps the relationship scene in the URL', async () => {
    const router = makeRouter()
    await router.push('/relationship-insights?scene=top-suppliers')
    await router.isReady()
    const wrapper = mount(RelationshipInsightsView, { global: { plugins: [createPinia(), router, ElementPlus] } })
    await wrapper.findAll('.el-tabs__item')[2]!.trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.query.scene).toBe('co-bidders')
    wrapper.unmount()
  })
})
