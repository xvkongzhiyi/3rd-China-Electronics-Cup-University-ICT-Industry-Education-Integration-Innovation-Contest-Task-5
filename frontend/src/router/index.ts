import { createRouter, createWebHistory, type RouteLocationGeneric, type RouteRecordRaw } from 'vue-router'
import AppLayout from '@/layouts/AppLayout.vue'
import { useAuthStore } from '@/stores/auth'

const withQuery = (path: string, key: string, value: string) => (route: RouteLocationGeneric) => ({ path, query: { ...route.query, [key]: value } })

export const routes: RouteRecordRaw[] = [
    { path: '/login', component: () => import('@/views/LoginView.vue'), meta: { title: '评审登录', public: true } },
    { path: '/', component: AppLayout, children: [
      { path: '', component: () => import('@/views/DashboardView.vue'), meta: { title: '工作台' } },
      { path: 'data-access', component: () => import('@/views/BatchView.vue'), meta: { title: '数据接入' } },
      { path: 'ask', component: () => import('@/views/AskView.vue'), meta: { title: '智能问数' } },
      { path: 'data-search', component: () => import('@/views/DataSearchView.vue'), meta: { title: '数据检索' } },
      { path: 'relationship-insights', component: () => import('@/views/RelationshipInsightsView.vue'), meta: { title: '关系洞察' } },
      { path: 'quality', component: () => import('@/views/QualityView.vue'), meta: { title: '运行质量' } },
      { path: 'batches', redirect: '/data-access' },
      { path: 'projects', redirect: withQuery('/data-search', 'tab', 'projects') },
      { path: 'items', redirect: withQuery('/data-search', 'tab', 'items') },
      { path: 'analytics/top-suppliers', redirect: withQuery('/relationship-insights', 'scene', 'top-suppliers') },
      { path: 'analytics/frequent-bidders', redirect: withQuery('/relationship-insights', 'scene', 'frequent-bidders') },
      { path: 'analytics/co-bidders', redirect: withQuery('/relationship-insights', 'scene', 'co-bidders') },
      { path: 'analytics/common-purchasers', redirect: withQuery('/relationship-insights', 'scene', 'common-purchasers') },
      { path: 'analytics/joint-bids', redirect: withQuery('/relationship-insights', 'scene', 'joint-bids') },
    ] },
    { path: '/:pathMatch(.*)*', redirect: '/' },
]

export const router = createRouter({ history: createWebHistory(), routes })

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  const authenticated = await auth.ensureSession()
  if (to.meta.public) return authenticated ? { path: '/' } : true
  if (!authenticated) return { path: '/login', query: { redirect: to.fullPath } }
  return true
})
