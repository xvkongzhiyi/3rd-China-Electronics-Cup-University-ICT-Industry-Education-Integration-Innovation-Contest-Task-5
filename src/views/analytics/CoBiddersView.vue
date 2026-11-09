<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { getCoBidders } from '@/api/analytics'
import { getErrorMessage } from '@/api/client'
import { useBatchStore } from '@/stores/batch'
import type { AnalyticsResponse, CoBiddersData, OrganizationSuggestion } from '@/types/api'
import OrganizationSelector from '@/components/OrganizationSelector.vue'
import AsyncState from '@/components/AsyncState.vue'
import BatchRequired from '@/components/BatchRequired.vue'
import MetricHeader from '@/components/MetricHeader.vue'
import BarChart from '@/components/BarChart.vue'
import AmountText from '@/components/AmountText.vue'
import SectionCard from '@/components/SectionCard.vue'

const { activeBatchId } = storeToRefs(useBatchStore())
const org = ref<OrganizationSuggestion | null>(null)
const result = ref<AnalyticsResponse<CoBiddersData> | null>(null)
const loading = ref(false)
const error = ref<string | null>(null)
const isEmpty = computed(() => !result.value || !result.value.data.all_participants.length)
async function query(): Promise<void> {
  if (!org.value || !activeBatchId.value) return
  loading.value = true
  error.value = null
  try { result.value = await getCoBidders(org.value.id, activeBatchId.value) }
  catch (reason) { error.value = getErrorMessage(reason) }
  finally { loading.value = false }
}
watch(activeBatchId, () => { org.value = null; result.value = null; error.value = null })
</script>

<template>
  <BatchRequired v-slot="{ batchId }">
    <div class="page-grid">
      <SectionCard class="filter-panel" title="查询条件" description="选择一个供应商，查看与其在同一采购包出现的主体。"><div class="filter-row"><div class="field" style="width:440px"><label>供应商</label><OrganizationSelector v-model="org" :batch-id="batchId" type="supplier" /></div><el-button type="primary" :loading="loading" :disabled="!org" @click="query">查询共同竞标主体</el-button></div></SectionCard>
      <AsyncState :loading="loading" :error="error" :empty="isEmpty" :empty-text="result ? '当前供应商没有共同竞标主体' : '请选择供应商开始查询'" @retry="query">
        <template v-if="result">
          <div class="summary-strip"><div><span>TOP 结果</span><strong>{{ result.data.top_co_bidders.length }}</strong></div><div><span>全部共同参与主体</span><strong>{{ result.data.all_participants.length }}</strong></div><div><span>后端查询耗时</span><strong>{{ result.query_ms }} ms</strong></div></div>
          <MetricHeader :definition="result.metric_definition" :query-ms="result.query_ms" />
          <SectionCard title="共同竞标主体 TOP5"><BarChart :labels="result.data.top_co_bidders.map(x => x.organization_name)" :values="result.data.top_co_bidders.map(x => x.common_package_count)" /></SectionCard>
          <SectionCard title="全部共同参与主体" description="图表仅展示 TOP5，完整后端结果保留在表格中。"><el-table :data="result.data.all_participants"><el-table-column prop="organization_name" label="主体" min-width="300" show-overflow-tooltip /><el-table-column prop="common_package_count" label="共同包数" width="120" /><el-table-column label="关联成交金额" width="200" align="right"><template #default="scope"><AmountText :value="scope.row.related_award_amount_fen" /></template></el-table-column></el-table></SectionCard>
        </template>
      </AsyncState>
    </div>
  </BatchRequired>
</template>
