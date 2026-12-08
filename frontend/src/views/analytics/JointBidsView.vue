<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { getJointBids } from '@/api/analytics'
import { getErrorMessage } from '@/api/client'
import { useBatchStore } from '@/stores/batch'
import type { AnalyticsResponse, JointBidsData, OrganizationSuggestion } from '@/types/api'
import MultiOrganizationSelector from '@/components/MultiOrganizationSelector.vue'
import AsyncState from '@/components/AsyncState.vue'
import BatchRequired from '@/components/BatchRequired.vue'
import MetricHeader from '@/components/MetricHeader.vue'
import BarChart from '@/components/BarChart.vue'
import AmountText from '@/components/AmountText.vue'
import SectionCard from '@/components/SectionCard.vue'
import { formatFen } from '@/utils/format'
import { hasValidOrganizationSet } from '@/utils/organizations'

const { activeBatchId } = storeToRefs(useBatchStore())
const selected = ref<OrganizationSuggestion[]>([])
const result = ref<AnalyticsResponse<JointBidsData> | null>(null)
const page = ref(1)
const loading = ref(false)
const error = ref<string | null>(null)
const valid = computed(() => hasValidOrganizationSet(selected.value))
const isEmpty = computed(() => !result.value || !result.value.data.items.length)
async function query(): Promise<void> {
  if (!valid.value || !activeBatchId.value) return
  loading.value = true
  error.value = null
  try { result.value = await getJointBids({ batch_id: activeBatchId.value, supplier_ids: selected.value.map((item) => item.id), page: page.value, size: 20 }) }
  catch (reason) { error.value = getErrorMessage(reason) }
  finally { loading.value = false }
}
function firstPageQuery(): void { page.value = 1; void query() }
watch(activeBatchId, () => { selected.value = []; result.value = null; page.value = 1; error.value = null })
</script>

<template>
  <BatchRequired v-slot="{ batchId }">
    <div class="page-grid">
      <SectionCard class="filter-panel" title="查询条件" description="同一采购包必须包含全部输入主体，前端只展示后端交集结果。"><div class="field" style="width:min(680px,100%)"><label>供应商 · 至少两个不同主体</label><MultiOrganizationSelector v-model="selected" :batch-id="batchId" /></div><el-button type="primary" style="margin-top:14px" :loading="loading" :disabled="!valid" @click="firstPageQuery">查询共同参与项目</el-button></SectionCard>
      <AsyncState :loading="loading" :error="error" :empty="isEmpty" :empty-text="result ? '当前供应商组合没有共同参与的采购包' : '选择至少两个不同供应商后开始查询'" @retry="query">
        <template v-if="result">
          <div class="summary-strip"><div><span>共同参与包数量</span><strong>{{ result.data.joint_package_count }}</strong></div><div><span>包成交总金额</span><strong>{{ formatFen(result.data.award_amount_fen) }}</strong></div><div><span>后端查询耗时</span><strong>{{ result.query_ms }} ms</strong></div></div>
          <MetricHeader :definition="result.metric_definition" :query-ms="result.query_ms" />
          <SectionCard title="共同参与项目结果" description="竞标结果同时使用文字标签呈现，不以颜色作为唯一信息。"><BarChart :labels="result.data.items.map(x => `${x.project_name} / ${x.package_key}`)" :values="result.data.items.map(x => x.award_amount_fen)" :value-formatter="value => formatFen(value)" color="#6695C2" /><el-table :data="result.data.items"><el-table-column prop="project_name" label="项目" min-width="250" show-overflow-tooltip /><el-table-column prop="package_key" label="采购包" width="100" /><el-table-column prop="purchaser_name" label="采购单位" min-width="180" show-overflow-tooltip /><el-table-column label="各主体竞标结果" min-width="300"><template #default="scope"><el-tag v-for="item in scope.row.supplier_results" :key="item.supplier_id" :type="item.result === '中标' ? 'success' : 'info'" style="margin:2px">{{ item.supplier_name }}：{{ item.result }}</el-tag></template></el-table-column><el-table-column label="包成交金额" width="170" align="right"><template #default="scope"><AmountText :value="scope.row.award_amount_fen" /></template></el-table-column></el-table><el-pagination v-model:current-page="page" :total="result.data.total" :page-size="result.data.size" layout="total, prev, pager, next" style="margin-top:16px" @current-change="query" /></SectionCard>
        </template>
      </AsyncState>
    </div>
  </BatchRequired>
</template>
