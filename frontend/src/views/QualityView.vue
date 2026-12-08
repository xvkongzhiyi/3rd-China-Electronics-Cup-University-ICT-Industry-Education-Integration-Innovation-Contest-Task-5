<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { CircleCheck, Cpu, DataAnalysis, OfficeBuilding } from '@element-plus/icons-vue'
import { useBatchStore } from '@/stores/batch'
import { useJobStore } from '@/stores/job'
import { getBatchQuality } from '@/api/batches'
import { getErrorMessage } from '@/api/client'
import type { QualityStats } from '@/types/api'
import AsyncState from '@/components/AsyncState.vue'
import BatchRequired from '@/components/BatchRequired.vue'
import BarChart from '@/components/BarChart.vue'
import PageHeader from '@/components/PageHeader.vue'
import SectionCard from '@/components/SectionCard.vue'
import KpiCard from '@/components/KpiCard.vue'

const { activeBatchId, activeBatch } = storeToRefs(useBatchStore())
const { currentJob } = storeToRefs(useJobStore())
const activeJob = computed(() => currentJob.value?.batch_id === activeBatchId.value ? currentJob.value : null)
const data = ref<QualityStats | null>(null)
const loading = ref(false)
const error = ref<string | null>(null)
let refreshTimer: ReturnType<typeof setInterval> | null = null
let qualityController: AbortController | null = null
async function load(silent = false, force = false): Promise<void> {
  const batchId = activeBatchId.value
  if (batchId === null) return
  if (qualityController) {
    if (!force) return
    qualityController.abort()
  }
  const controller = new AbortController()
  qualityController = controller
  if (!silent || !data.value) loading.value = true
  try {
    const result = await getBatchQuality(batchId, controller.signal)
    if (!controller.signal.aborted && activeBatchId.value === batchId) { data.value = result; error.value = null }
  } catch (reason) {
    if (!controller.signal.aborted && !data.value) error.value = getErrorMessage(reason)
  } finally {
    if (qualityController === controller) { qualityController = null; loading.value = false }
  }
}
watch(activeBatchId, () => {
  qualityController?.abort()
  qualityController = null
  data.value = null
  error.value = null
  void load()
}, { immediate: true })
watch(() => activeJob.value?.status, (status, previous) => {
  if ((status === 'completed' || status === 'failed') && status !== previous) void load(true, true)
})
onMounted(() => {
  refreshTimer = setInterval(() => {
    if (activeBatchId.value === null) return
    const status = activeJob.value?.status || activeBatch.value?.status
    if (status !== 'completed' && status !== 'failed') void load(true)
  }, 20_000)
})
onBeforeUnmount(() => { if (refreshTimer) clearInterval(refreshTimer); qualityController?.abort() })
</script>

<template>
  <div class="page-grid">
    <PageHeader title="运行质量" description="集中查看当前批次的数据规模、处理结果、主体规模与技术处理指标。" :icon="CircleCheck" eyebrow="Quality observability" />
    <BatchRequired>
      <AsyncState :loading="loading" :error="error" :empty="!data" empty-text="当前批次暂无质量统计" @retry="load">
        <template v-if="data">
          <div class="kpi-grid">
            <KpiCard label="成功解析" :value="data.parsed" note="已完成正文或附件解析" :icon="CircleCheck" tone="success" />
            <KpiCard label="处理失败" :value="data.failed" note="保留失败数量并支持定位" :icon="DataAnalysis" :tone="data.failed ? 'danger' : 'neutral'" />
            <KpiCard label="待人工复核" :value="data.review_required" note="低置信度或异常记录" :icon="OfficeBuilding" :tone="data.review_required ? 'warning' : 'neutral'" />
            <KpiCard label="结构化标的" :value="data.line_items" note="七字段检索记录" :icon="Cpu" tone="brand" />
          </div>
          <div class="quality-group-grid">
            <SectionCard title="数据规模" compact><div class="mini-metrics"><div class="mini-metric"><span>公告</span><strong>{{ data.notices.toLocaleString() }}</strong></div><div class="mini-metric"><span>附件</span><strong>{{ data.attachments.toLocaleString() }}</strong></div><div class="mini-metric"><span>标的</span><strong>{{ data.line_items.toLocaleString() }}</strong></div></div></SectionCard>
            <SectionCard title="处理结果" compact><div class="mini-metrics"><div class="mini-metric"><span>已解析</span><strong>{{ data.parsed.toLocaleString() }}</strong></div><div class="mini-metric"><span>失败</span><strong>{{ data.failed.toLocaleString() }}</strong></div><div class="mini-metric"><span>需复核</span><strong>{{ data.review_required.toLocaleString() }}</strong></div></div></SectionCard>
            <SectionCard title="主体规模" compact><div class="mini-metrics"><div class="mini-metric"><span>采购单位</span><strong>{{ data.purchasers?.toLocaleString() ?? '—' }}</strong></div><div class="mini-metric"><span>供应商</span><strong>{{ data.suppliers?.toLocaleString() ?? '—' }}</strong></div><div class="mini-metric"><span>投标人</span><strong>{{ data.bidders?.toLocaleString() ?? '—' }}</strong></div></div></SectionCard>
            <SectionCard title="处理技术" compact><div class="mini-metrics"><div class="mini-metric"><span>OCR 页</span><strong>{{ data.ocr_pages.toLocaleString() }}</strong></div><div class="mini-metric"><span>模型调用</span><strong>{{ data.model_calls.toLocaleString() }}</strong></div><div class="mini-metric"><span>缓存命中</span><strong>{{ data.cache_hits.toLocaleString() }}</strong></div></div></SectionCard>
          </div>
          <div class="charts-grid">
            <SectionCard title="缺失字段分布" description="仅反映来源与抽取结果中的缺失统计，不用 0 填补空值。"><BarChart :labels="data.missing_fields.map(x => x.name)" :values="data.missing_fields.map(x => x.count)" color="#0F2770" /></SectionCard>
            <SectionCard title="文件格式分布" description="当前批次已处理附件的格式构成。"><BarChart :labels="data.file_formats.map(x => x.name)" :values="data.file_formats.map(x => x.count)" color="#6695C2" /></SectionCard>
          </div>
        </template>
      </AsyncState>
    </BatchRequired>
  </div>
</template>
