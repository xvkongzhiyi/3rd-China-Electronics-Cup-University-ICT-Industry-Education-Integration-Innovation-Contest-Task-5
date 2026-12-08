<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { useRouter } from 'vue-router'
import { CircleCheck, DataAnalysis, Document, Search, Share, UploadFilled, Warning } from '@element-plus/icons-vue'
import { useBatchStore } from '@/stores/batch'
import { useJobStore } from '@/stores/job'
import { getBatchQuality } from '@/api/batches'
import { getErrorMessage } from '@/api/client'
import type { QualityStats } from '@/types/api'
import { formatJobDuration, jobElapsedSeconds } from '@/utils/format'
import { formatStage } from '@/utils/status'
import AsyncState from '@/components/AsyncState.vue'
import BatchRequired from '@/components/BatchRequired.vue'
import BarChart from '@/components/BarChart.vue'
import KpiCard from '@/components/KpiCard.vue'
import SectionCard from '@/components/SectionCard.vue'
import StatusTag from '@/components/StatusTag.vue'
import WorkflowStepper from '@/components/WorkflowStepper.vue'

const router = useRouter()
const batchStore = useBatchStore()
const { activeBatchId, activeBatch } = storeToRefs(batchStore)
const { currentJob, networkError } = storeToRefs(useJobStore())
const data = ref<QualityStats | null>(null)
const loading = ref(false)
const error = ref<string | null>(null)
const now = ref(Date.now())
const activeJob = computed(() => currentJob.value?.batch_id === activeBatchId.value ? currentJob.value : null)
const progress = computed(() => activeJob.value?.total ? Math.min(100, Math.round(activeJob.value.processed / activeJob.value.total * 100)) : 0)
const elapsedSeconds = computed(() => activeJob.value ? jobElapsedSeconds(activeJob.value, now.value) : null)
const elapsed = computed(() => elapsedSeconds.value === null ? null : formatJobDuration(elapsedSeconds.value))
const secondsPerNotice = computed(() => activeJob.value?.status === 'completed' && elapsedSeconds.value !== null && activeJob.value.total > 0
  ? (elapsedSeconds.value / activeJob.value.total).toFixed(3) : null)
let refreshTimer: ReturnType<typeof setInterval> | null = null
let clock: ReturnType<typeof setInterval> | null = null
let qualityController: AbortController | null = null
const shortcuts = [
  { title: '上传新批次', description: '提交 HTML 与附件外层 ZIP', icon: UploadFilled, to: '/data-access' },
  { title: '检索结构化标的', description: '筛选七字段并查看来源证据', icon: Search, to: '/data-search?tab=items' },
  { title: '进入关系洞察', description: '执行五个业务关系场景查询', icon: Share, to: '/relationship-insights?scene=top-suppliers' },
  { title: '查看运行质量', description: '核对缺失字段与处理质量', icon: CircleCheck, to: '/quality' },
]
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
  clock = setInterval(() => { now.value = Date.now() }, 1000)
  refreshTimer = setInterval(() => {
    if (activeBatchId.value === null) return
    const status = activeJob.value?.status || activeBatch.value?.status
    if (status === 'completed' || status === 'failed') return
    void load(true)
  }, 20_000)
})
onBeforeUnmount(() => {
  if (clock) clearInterval(clock)
  if (refreshTimer) clearInterval(refreshTimer)
  qualityController?.abort()
})
</script>

<template>
  <div class="page-grid dashboard-page">
    <section class="hero-card">
      <div class="hero-card__content">
        <span class="hero-card__label"><DataAnalysis style="width:16px" /> 数据处理与关系分析一体化工作台</span>
        <h2>让公开行业数据，从文档变成可查询的实体关系</h2>
        <p>上传批次后，系统依次完成文档解析、实体抽取、质量校验与关系建模，并在同一批次范围内提供检索、五类洞察和标准结果导出。</p>
        <div class="hero-card__meta">
          <template v-if="activeBatch"><el-tag effect="plain">当前批次：{{ activeBatch.name }}</el-tag><StatusTag :status="activeBatch.status" /></template>
          <el-tag v-else type="warning" effect="plain">尚未选择批次</el-tag>
          <el-button type="primary" @click="router.push('/data-access')"><el-icon><UploadFilled /></el-icon>数据接入</el-button>
        </div>
      </div>
    </section>

    <SectionCard title="从上传到可查询" description="任务完成即表示结果已经可以检索、分析并下载。">
      <WorkflowStepper :status="activeJob?.status || activeBatch?.status" :current-stage="activeJob?.current_stage" />
      <template v-if="activeJob">
        <div class="progress-meta"><span>当前阶段：{{ formatStage(activeJob.current_stage) }}</span><span>已处理 {{ activeJob.processed }} / {{ activeJob.total }}，失败 {{ activeJob.failed }}</span></div>
        <el-progress :percentage="progress" :status="activeJob.status === 'failed' ? 'exception' : activeJob.status === 'completed' ? 'success' : undefined" />
        <div class="progress-meta"><span>总体进度按已处理公告数计算；阶段图仅显示当前流程状态。</span><span v-if="elapsed">导入完成至{{ activeJob.finished_at ? '任务结束' : '现在' }}：{{ elapsed }}<template v-if="secondsPerNotice"> · {{ secondsPerNotice }} 秒/篇</template></span></div>
        <p v-if="elapsed" class="progress-note">含附件解析、OCR、抽取和入库，不含浏览器上传时间。</p>
      </template>
      <el-alert v-if="networkError" :title="networkError" type="warning" :closable="false" show-icon />
    </SectionCard>

    <BatchRequired>
      <AsyncState :loading="loading" :error="error" :empty="!data" empty-text="当前批次暂无质量统计" @retry="load">
        <template v-if="data">
          <div class="kpi-grid">
            <KpiCard label="采购公告" :value="data.notices" note="当前批次已入库公告" :icon="Document" tone="gold" />
            <KpiCard label="成功解析" :value="data.parsed" note="已形成可用解析结果" :icon="CircleCheck" tone="success" />
            <KpiCard label="结构化标的" :value="data.line_items" note="可检索的七字段记录" :icon="DataAnalysis" tone="brand" />
            <KpiCard label="待人工复核" :value="data.review_required" note="低置信度或异常记录" :icon="Warning" :tone="data.review_required ? 'warning' : 'neutral'" />
          </div>

          <el-alert v-if="data.failed || data.review_required" :type="data.failed ? 'error' : 'warning'" :closable="false" show-icon>
            <template #title>当前批次有 {{ data.failed }} 条处理失败、{{ data.review_required }} 条需要复核；已成功的数据仍可继续检索和分析。</template>
          </el-alert>

          <SectionCard title="快捷入口" description="从当前批次直接进入最常用的评审路径。">
            <div class="quick-grid">
              <button v-for="item in shortcuts" :key="item.to" type="button" class="quick-card" @click="router.push(item.to)">
                <span class="quick-card__icon"><component :is="item.icon" /></span><strong>{{ item.title }}</strong><span>{{ item.description }}</span>
              </button>
            </div>
          </SectionCard>

          <div class="charts-grid">
            <SectionCard title="缺失字段分布" description="帮助识别来源缺失或需要复核的字段。"><BarChart :labels="data.missing_fields.map(x => x.name)" :values="data.missing_fields.map(x => x.count)" /></SectionCard>
            <SectionCard title="文件格式分布" description="展示当前批次附件处理构成。"><BarChart :labels="data.file_formats.map(x => x.name)" :values="data.file_formats.map(x => x.count)" color="#6695C2" /></SectionCard>
          </div>
        </template>
      </AsyncState>
    </BatchRequired>
  </div>
</template>
