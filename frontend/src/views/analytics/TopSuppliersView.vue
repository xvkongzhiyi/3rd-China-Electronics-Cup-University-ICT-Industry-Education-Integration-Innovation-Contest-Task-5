<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { getTopSuppliers } from '@/api/analytics'
import { getErrorMessage } from '@/api/client'
import { useBatchStore } from '@/stores/batch'
import type { AnalyticsResponse, OrganizationSuggestion, TopSuppliersData } from '@/types/api'
import OrganizationSelector from '@/components/OrganizationSelector.vue'
import AsyncState from '@/components/AsyncState.vue'
import BatchRequired from '@/components/BatchRequired.vue'
import MetricHeader from '@/components/MetricHeader.vue'
import BarChart from '@/components/BarChart.vue'
import AmountText from '@/components/AmountText.vue'
import SectionCard from '@/components/SectionCard.vue'
import { formatFen } from '@/utils/format'

const { activeBatchId } = storeToRefs(useBatchStore())
const org = ref<OrganizationSuggestion | null>(null)
const result = ref<AnalyticsResponse<TopSuppliersData> | null>(null)
const loading = ref(false)
const error = ref<string | null>(null)
const isEmpty = computed(() => !result.value || (!result.value.data.award_suppliers.length && !result.value.data.product_suppliers.length))
async function query(): Promise<void> {
  if (!org.value || !activeBatchId.value) return
  loading.value = true
  error.value = null
  try { result.value = await getTopSuppliers(org.value.id, activeBatchId.value) }
  catch (reason) { error.value = getErrorMessage(reason) }
  finally { loading.value = false }
}
watch(activeBatchId, () => { org.value = null; result.value = null; error.value = null })
</script>

<template>
  <BatchRequired v-slot="{ batchId }">
    <div class="page-grid">
      <SectionCard class="filter-panel" title="查询条件" description="选择一个采购单位，查询其合作供应商榜单。">
        <div class="filter-row"><div class="field" style="width:440px"><label>采购单位</label><OrganizationSelector v-model="org" :batch-id="batchId" type="purchaser" /></div><el-button type="primary" :loading="loading" :disabled="!org" @click="query">查询合作供应商</el-button></div>
      </SectionCard>
      <AsyncState :loading="loading" :error="error" :empty="isEmpty" :empty-text="result ? '当前采购单位暂无合作供应商结果' : '请选择采购单位开始查询'" @retry="query">
        <template v-if="result">
          <div class="summary-strip"><div><span>中标供应商结果</span><strong>{{ result.data.award_suppliers.length }}</strong></div><div><span>产品供应商结果</span><strong>{{ result.data.product_suppliers.length }}</strong></div><div><span>后端查询耗时</span><strong>{{ result.query_ms }} ms</strong></div></div>
          <MetricHeader :definition="result.metric_definition" :query-ms="result.query_ms" />
          <SectionCard title="中标供应商 · 金额 TOP5" description="中标供应商与产品供应商分开呈现，不混合口径。">
            <div class="charts-grid"><BarChart :labels="result.data.award_suppliers.map(x => x.organization_name)" :values="result.data.award_suppliers.map(x => x.amount_fen)" :value-formatter="value => formatFen(value)" /><el-table :data="result.data.award_suppliers"><el-table-column prop="organization_name" label="主体" min-width="230" show-overflow-tooltip /><el-table-column prop="cooperation_count" label="合作次数" width="100" /><el-table-column label="金额" width="170" align="right"><template #default="scope"><AmountText :value="scope.row.amount_fen" /></template></el-table-column></el-table></div>
          </SectionCard>
          <SectionCard title="产品供应商 · 独立口径" description="直接展示后端返回结果，不在前端重新排序或汇总。">
            <el-table :data="result.data.product_suppliers"><el-table-column prop="organization_name" label="主体" min-width="260" show-overflow-tooltip /><el-table-column prop="cooperation_count" label="合作次数" width="120" /><el-table-column label="金额" width="180" align="right"><template #default="scope"><AmountText :value="scope.row.amount_fen" /></template></el-table-column></el-table>
          </SectionCard>
        </template>
      </AsyncState>
    </div>
  </BatchRequired>
</template>
