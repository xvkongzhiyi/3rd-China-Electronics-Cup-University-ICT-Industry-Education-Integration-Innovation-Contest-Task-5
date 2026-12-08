<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { getFrequentBidders } from '@/api/analytics'
import { getErrorMessage } from '@/api/client'
import { useBatchStore } from '@/stores/batch'
import type { AnalyticsResponse, FrequentBiddersData, OrganizationSuggestion } from '@/types/api'
import OrganizationSelector from '@/components/OrganizationSelector.vue'
import AsyncState from '@/components/AsyncState.vue'
import BatchRequired from '@/components/BatchRequired.vue'
import MetricHeader from '@/components/MetricHeader.vue'
import BarChart from '@/components/BarChart.vue'
import SectionCard from '@/components/SectionCard.vue'

const { activeBatchId } = storeToRefs(useBatchStore())
const org = ref<OrganizationSuggestion | null>(null)
const result = ref<AnalyticsResponse<FrequentBiddersData> | null>(null)
const loading = ref(false)
const error = ref<string | null>(null)
const isEmpty = computed(() => !result.value || (!result.value.data.bidders.length && !result.value.data.pairs.length))
async function query(): Promise<void> {
  if (!org.value || !activeBatchId.value) return
  loading.value = true
  error.value = null
  try { result.value = await getFrequentBidders(org.value.id, activeBatchId.value) }
  catch (reason) { error.value = getErrorMessage(reason) }
  finally { loading.value = false }
}
watch(activeBatchId, () => { org.value = null; result.value = null; error.value = null })
</script>

<template>
  <BatchRequired v-slot="{ batchId }">
    <div class="page-grid">
      <SectionCard class="filter-panel" title="查询条件" description="选择一个采购单位，查询高频投标主体和无序二元组合。"><div class="filter-row"><div class="field" style="width:440px"><label>采购单位</label><OrganizationSelector v-model="org" :batch-id="batchId" type="purchaser" /></div><el-button type="primary" :loading="loading" :disabled="!org" @click="query">查询投标关系</el-button></div></SectionCard>
      <AsyncState :loading="loading" :error="error" :empty="isEmpty" :empty-text="result ? '当前采购单位暂无投标关系结果' : '请选择采购单位开始查询'" @retry="query">
        <template v-if="result">
          <div class="summary-strip"><div><span>投标主体结果</span><strong>{{ result.data.bidders.length }}</strong></div><div><span>二元组合结果</span><strong>{{ result.data.pairs.length }}</strong></div><div><span>后端查询耗时</span><strong>{{ result.query_ms }} ms</strong></div></div>
          <MetricHeader :definition="result.metric_definition" :query-ms="result.query_ms" />
          <div class="charts-grid">
            <SectionCard title="高频投标主体 TOP5"><BarChart :labels="result.data.bidders.map(x => x.organization_name)" :values="result.data.bidders.map(x => x.package_count)" /><el-table :data="result.data.bidders"><el-table-column prop="organization_name" label="主体" min-width="220" show-overflow-tooltip /><el-table-column prop="package_count" label="参与包数" width="100" /></el-table></SectionCard>
            <SectionCard title="高频二元组合"><BarChart :labels="result.data.pairs.map(x => x.organization_names.join(' + '))" :values="result.data.pairs.map(x => x.common_package_count)" color="#6695C2" /><el-table :data="result.data.pairs"><el-table-column label="主体组合" min-width="260"><template #default="scope">{{ scope.row.organization_names.join(' + ') }}</template></el-table-column><el-table-column prop="common_package_count" label="共同包数" width="100" /></el-table></SectionCard>
          </div>
        </template>
      </AsyncState>
    </div>
  </BatchRequired>
</template>
