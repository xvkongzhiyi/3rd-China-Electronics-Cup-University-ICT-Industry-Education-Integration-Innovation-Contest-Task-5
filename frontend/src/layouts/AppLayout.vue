<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { useRoute, useRouter } from 'vue-router'
import { ChatDotRound, CircleCheck, DataBoard, Expand, Fold, Grid, Search, Share, SwitchButton, UploadFilled, User } from '@element-plus/icons-vue'
import BatchSelector from '@/components/BatchSelector.vue'
import { shouldEnableMock } from '@/utils/mock'
import { useAuthStore } from '@/stores/auth'
import { useBatchStore } from '@/stores/batch'
import { useJobStore } from '@/stores/job'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const batchStore = useBatchStore()
const jobStore = useJobStore()
const { activeBatchId } = storeToRefs(batchStore)
const { currentJob } = storeToRefs(jobStore)
const collapsed = ref(false)
const menu = [
  { path: '/', label: '工作台', icon: DataBoard },
  { path: '/data-access', label: '数据接入', icon: UploadFilled },
  { path: '/data-search', label: '数据检索', icon: Search },
  { path: '/relationship-insights', label: '关系洞察', icon: Share },
  { path: '/quality', label: '运行质量', icon: CircleCheck },
  { path: '/ask', label: '智能问数', icon: ChatDotRound },
]
const activePath = computed(() => route.path)
const sectionTitle = computed(() => String(route.meta.title || '工作台'))
const mockEnabled = shouldEnableMock(import.meta.env)
function syncViewport(): void { if (window.innerWidth <= 1024) collapsed.value = true }
onMounted(() => { syncViewport(); window.addEventListener('resize', syncViewport); void batchStore.loadBatches() })
watch(activeBatchId, (batchId) => { void jobStore.followBatch(batchId) }, { immediate: true })
watch(() => currentJob.value?.status, (status, previous) => {
  if ((status === 'completed' || status === 'failed') && status !== previous) void batchStore.loadBatches()
})
onBeforeUnmount(() => { window.removeEventListener('resize', syncViewport); jobStore.stopPolling() })
async function signOut(): Promise<void> { await auth.signOut(); await router.replace('/login') }
</script>

<template>
  <el-container class="app-shell" :class="{ 'app-shell--ask': route.path === '/ask' }">
    <el-aside :width="collapsed ? '68px' : '228px'" class="sidebar" :class="{ 'sidebar--collapsed': collapsed }">
      <div class="brand"><div class="brand-mark"><Grid /></div><div class="brand-copy"><strong>政采智析</strong><small>行业数据关系分析平台</small></div></div>
      <el-menu router :collapse="collapsed" :collapse-transition="false" :default-active="activePath">
        <el-menu-item v-for="item in menu" :key="item.path" :index="item.path" :aria-label="item.label"><el-icon><component :is="item.icon" /></el-icon><template #title>{{ item.label }}</template></el-menu-item>
      </el-menu>
      <div class="sidebar-footer">中国电子杯 · 赛题五</div>
    </el-aside>
    <el-container>
      <el-header class="topbar">
        <div class="topbar__identity">
          <el-button class="topbar__toggle" circle text :aria-label="collapsed ? '展开导航' : '折叠导航'" @click="collapsed = !collapsed"><el-icon><Expand v-if="collapsed" /><Fold v-else /></el-icon></el-button>
          <div class="topbar__title"><div class="eyebrow">{{ sectionTitle }} · 中国电子杯赛题五</div><h1>行业数据实体挖掘与关系分析平台</h1></div>
        </div>
        <div class="topbar__tools"><el-tag v-if="mockEnabled" class="mock-badge" effect="plain" round>演示数据</el-tag><BatchSelector /><el-dropdown trigger="click"><el-button class="account-button" text><el-icon><User /></el-icon><span>{{ auth.username || 'reviewer' }}</span></el-button><template #dropdown><el-dropdown-menu><el-dropdown-item :icon="SwitchButton" @click="signOut">退出登录</el-dropdown-item></el-dropdown-menu></template></el-dropdown></div>
      </el-header>
      <el-main class="main-content"><div class="page-container"><router-view /></div></el-main>
    </el-container>
  </el-container>
</template>

<style scoped>
.app-shell--ask { height: 100dvh; min-height: 0; }
.app-shell--ask > .el-container { min-height: 0; }
.app-shell--ask .main-content { display: flex; min-height: 0; overflow: hidden; }
.app-shell--ask .page-container { display: flex; min-height: 0; }
</style>
