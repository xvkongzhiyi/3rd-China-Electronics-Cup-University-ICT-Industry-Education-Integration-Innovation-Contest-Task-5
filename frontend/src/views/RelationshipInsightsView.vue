<script setup lang="ts">
import { computed, defineAsyncComponent } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Share } from '@element-plus/icons-vue'
import PageHeader from '@/components/PageHeader.vue'
import SceneIntro from '@/components/SceneIntro.vue'

type SceneKey = 'top-suppliers' | 'frequent-bidders' | 'co-bidders' | 'common-purchasers' | 'joint-bids'
const route = useRoute()
const router = useRouter()
const scenes = [
  { key: 'top-suppliers', tab: '01 合作供应商', title: '合作供应商', description: '识别指定采购单位金额领先的合作主体，并区分中标供应商和产品供应商口径。', input: '一个采购单位', output: '供应商 TOP5、次数与金额', component: defineAsyncComponent(() => import('@/views/analytics/TopSuppliersView.vue')) },
  { key: 'frequent-bidders', tab: '02 高频投标与组合', title: '高频投标与组合', description: '查看指定采购单位的高频参与主体及同包出现的二元组合。', input: '一个采购单位', output: '投标主体与协同组合', component: defineAsyncComponent(() => import('@/views/analytics/FrequentBiddersView.vue')) },
  { key: 'co-bidders', tab: '03 共同竞标主体', title: '共同竞标主体', description: '围绕一个供应商识别共同出现在采购包中的其他参与主体。', input: '一个供应商', output: '共同包数与关联成交金额', component: defineAsyncComponent(() => import('@/views/analytics/CoBiddersView.vue')) },
  { key: 'common-purchasers', tab: '04 共同采购单位', title: '共同采购单位', description: '查询与全部选定中标供应商均有真实合作关系的采购单位。', input: '至少两个中标供应商', output: '采购单位交集与分主体统计', component: defineAsyncComponent(() => import('@/views/analytics/CommonPurchasersView.vue')) },
  { key: 'joint-bids', tab: '05 共同参与项目', title: '共同参与项目', description: '查询全部选定供应商共同参与的采购包及每个主体的竞标结果。', input: '至少两个供应商', output: '项目、采购包、结果与金额', component: defineAsyncComponent(() => import('@/views/analytics/JointBidsView.vue')) },
] as const
const validScenes = scenes.map((scene) => scene.key)
const activeScene = computed<SceneKey>({
  get: () => validScenes.includes(route.query.scene as SceneKey) ? route.query.scene as SceneKey : 'top-suppliers',
  set: (value) => { void router.replace({ query: { ...route.query, scene: value } }) },
})
const currentScene = computed(() => scenes.find((scene) => scene.key === activeScene.value) ?? scenes[0])
</script>

<template>
  <div class="page-grid">
    <PageHeader title="关系洞察" description="五个业务场景共享同一批次与统一查询口径，所有排名、交集、次数和金额均由后端返回。" :icon="Share" eyebrow="Relationship workspace" />
    <el-tabs v-model="activeScene" class="workspace-tabs workspace-tabs--scenes"><el-tab-pane v-for="scene in scenes" :key="scene.key" :label="scene.tab" :name="scene.key" /></el-tabs>
    <SceneIntro :number="currentScene.tab.slice(0, 2)" :title="currentScene.title" :description="currentScene.description" :input="currentScene.input" :output="currentScene.output" />
    <component :is="currentScene.component" />
  </div>
</template>
