<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { useRouter } from 'vue-router'
import { Search } from '@element-plus/icons-vue'
import { listProjects } from '@/api/resources'
import { getErrorMessage } from '@/api/client'
import { useBatchStore } from '@/stores/batch'
import type { ProjectSummary } from '@/types/api'
import AsyncState from '@/components/AsyncState.vue'
import BatchRequired from '@/components/BatchRequired.vue'
import SectionCard from '@/components/SectionCard.vue'

const router = useRouter()
const { activeBatchId } = storeToRefs(useBatchStore())
const filters = reactive({ q: '', purchaser: '', supplier: '' })
const rows = ref<ProjectSummary[]>([])
const total = ref(0)
const page = ref(1)
const loading = ref(false)
const error = ref<string | null>(null)
const conditionSummary = computed(() => Object.entries(filters).filter(([, value]) => value).map(([key, value]) => `${({ q: '项目', purchaser: '采购单位', supplier: '供应商' } as Record<string, string>)[key]}：${value}`).join('；') || '全部项目')
async function load(): Promise<void> {
  if (!activeBatchId.value) return
  loading.value = true
  error.value = null
  try {
    const result = await listProjects({ batch_id: activeBatchId.value, ...filters, page: page.value, size: 20 })
    rows.value = result.items
    total.value = result.total
  } catch (reason) { error.value = getErrorMessage(reason) }
  finally { loading.value = false }
}
function search(): void { page.value = 1; void load() }
function reset(): void { Object.assign(filters, { q: '', purchaser: '', supplier: '' }); search() }
function viewItems(project: ProjectSummary): void { void router.push({ path: '/data-search', query: { tab: 'items', q: project.name } }) }
watch(activeBatchId, () => { rows.value = []; total.value = 0; page.value = 1; void load() }, { immediate: true })
</script>

<template>
  <BatchRequired>
    <div class="page-grid">
      <SectionCard class="filter-panel" title="项目筛选" description="筛选条件始终限定在当前批次。" :icon="Search">
        <div class="filter-row">
          <div class="field"><label>项目名称</label><el-input v-model="filters.q" clearable placeholder="输入项目名称" @keyup.enter="search" /></div>
          <div class="field"><label>采购单位</label><el-input v-model="filters.purchaser" clearable placeholder="输入采购单位" @keyup.enter="search" /></div>
          <div class="field"><label>中标供应商</label><el-input v-model="filters.supplier" clearable placeholder="输入中标供应商" @keyup.enter="search" /></div>
          <el-button type="primary" :loading="loading" @click="search"><el-icon><Search /></el-icon>检索</el-button><el-button :disabled="loading" @click="reset">重置</el-button>
        </div>
      </SectionCard>
      <SectionCard title="项目结果" description="点击“查看标的”会切换到标的页签并携带项目名称。">
        <div class="result-meta"><span>共 {{ total.toLocaleString() }} 个项目</span><span>当前条件：{{ conditionSummary }}</span></div>
        <AsyncState :loading="loading" :error="error" :empty="rows.length === 0" empty-text="当前条件下没有匹配项目，可重置筛选后重试" @retry="load">
          <el-table :data="rows" table-layout="fixed">
            <el-table-column prop="name" label="项目名称" min-width="320"><template #default="scope"><el-tooltip :content="scope.row.name" placement="top"><span class="table-name">{{ scope.row.name }}</span></el-tooltip></template></el-table-column>
            <el-table-column prop="source_uuid" label="公告 UUID" width="210"><template #default="scope"><span class="mono-id">{{ scope.row.source_uuid }}</span></template></el-table-column>
            <el-table-column prop="purchaser_name" label="采购单位" min-width="220" show-overflow-tooltip />
            <el-table-column prop="notice_type" label="公告类型" width="120" />
            <el-table-column label="相关标的" width="110" fixed="right"><template #default="scope"><el-button link type="primary" @click="viewItems(scope.row)">查看标的</el-button></template></el-table-column>
          </el-table>
          <el-pagination v-model:current-page="page" :total="total" :page-size="20" layout="total, prev, pager, next" style="margin-top:16px" @current-change="load" />
        </AsyncState>
      </SectionCard>
    </div>
  </BatchRequired>
</template>
