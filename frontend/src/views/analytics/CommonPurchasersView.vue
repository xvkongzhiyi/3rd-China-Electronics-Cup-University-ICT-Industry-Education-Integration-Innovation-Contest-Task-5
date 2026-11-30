<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { getCommonPurchasers } from '@/api/analytics'
import { getErrorMessage } from '@/api/client'
import { useBatchStore } from '@/stores/batch'
import type { AnalyticsResponse, CommonPurchaser, OrganizationSuggestion } from '@/types/api'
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
const result = ref<AnalyticsResponse<CommonPurchaser[]> | null>(null)
const loading = ref(false)
const error = ref<string | null>(null)
const valid = computed(() => hasValidOrganizationSet(selected.value))
const isEmpty = computed(() => !result.value || !result.value.data.length)
async function query(): Promise<void> {
  if (!valid.value || !activeBatchId.value) return
  loading.value = true
  error.value = null
  try { result.value = await getCommonPurchasers({ batch_id: activeBatchId.value, supplier_ids: selected.value.map((item) => item.id) }) }
  catch (reason) { error.value = getErrorMessage(reason) }
  finally { loading.value = false }
}
watch(activeBatchId, () => { selected.value = []; result.value = null; error.value = null })
</script>

<template>
  <BatchRequired v-slot="{ batchId }">
    <div class="page-grid">
      <SectionCard class="filter-panel" title="查询条件" description="仅保留与全部选中供应商均有真实合作的采购单位。"><div class="field" style="width:min(680px,100%)"><label>中标供应商 · 至少两个不同主体</label><MultiOrganizationSelector v-model="selected" :batch-id="batchId" /></div><el-button type="primary" style="margin-top:14px" :loading="loading" :disabled="!valid" @click="query">查询共同采购单位</el-button></SectionCard>
      <AsyncState :loading="loading" :error="error" :empty="isEmpty" :empty-text="result ? '当前供应商组合没有共同采购单位' : '选择至少两个不同供应商后开始查询'" @retry="query">
        <template v-if="result">
          <div class="summary-strip"><div><span>共同采购单位</span><strong>{{ result.data.length }}</strong></div><div><span>已选供应商</span><strong>{{ selected.length }}</strong></div><div><span>后端查询耗时</span><strong>{{ result.query_ms }} ms</strong></div></div>
          <MetricHeader :definition="result.metric_definition" :query-ms="result.query_ms" />
          <SectionCard title="共同采购单位结果" description="每行保留后端返回的各供应商次数、金额和选定主体合计。"><div class="charts-grid"><BarChart :labels="result.data.map(x => x.purchaser_name)" :values="result.data.map(x => x.selected_supplier_amount_fen)" :value-formatter="value => formatFen(value)" /><el-table :data="result.data"><el-table-column prop="purchaser_name" label="共同采购单位" min-width="220" show-overflow-tooltip /><el-table-column label="各供应商次数与金额" min-width="390"><template #default="scope"><div v-for="item in scope.row.per_supplier" :key="item.supplier_id" style="margin:4px 0">{{ item.supplier_name }}：{{ item.cooperation_count }} 次 / <AmountText :value="item.amount_fen" /></div></template></el-table-column><el-table-column label="选定主体合计" width="180" align="right"><template #default="scope"><AmountText :value="scope.row.selected_supplier_amount_fen" /></template></el-table-column></el-table></div></SectionCard>
        </template>
      </AsyncState>
    </div>
  </BatchRequired>
</template>
