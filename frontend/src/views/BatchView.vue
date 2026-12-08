<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { ElMessage, ElMessageBox, type FormInstance, type FormRules, type UploadFile } from 'element-plus'
import { Download, Files, UploadFilled } from '@element-plus/icons-vue'
import { listBatches, setBatchVisibility, uploadBatch } from '@/api/batches'
import { getErrorMessage } from '@/api/client'
import { useBatchStore } from '@/stores/batch'
import { useJobStore } from '@/stores/job'
import { downloadXlsx } from '@/utils/download'
import { formatFileSize, formatJobDuration, jobElapsedSeconds } from '@/utils/format'
import { formatStage } from '@/utils/status'
import type { Batch, BatchType } from '@/types/api'
import PageHeader from '@/components/PageHeader.vue'
import SectionCard from '@/components/SectionCard.vue'
import StatusTag from '@/components/StatusTag.vue'
import WorkflowStepper from '@/components/WorkflowStepper.vue'

const batchStore = useBatchStore()
const jobStore = useJobStore()
const { activeBatchId } = storeToRefs(batchStore)
const { currentJob, networkError } = storeToRefs(jobStore)
const formRef = ref<FormInstance>()
const form = reactive<{ name: string; batch_type: BatchType }>({ name: '', batch_type: 'user' })
const htmlFile = ref<File | null>(null)
const attachmentFile = ref<File | null>(null)
const uploading = ref(false)
const uploadPercent = ref(0)
const exportingId = ref<number | null>(null)
const visibilityId = ref<number | null>(null)
const showHidden = ref(false)
const managementBatches = ref<Batch[]>([])
let managementRequest = 0
const displayedBatches = computed(() => showHidden.value ? managementBatches.value : managementBatches.value.filter((batch) => !batch.is_hidden))
const rules: FormRules = { name: [{ required: true, message: '请输入批次名称', trigger: 'blur' }] }
const progress = computed(() => currentJob.value?.total ? Math.round(currentJob.value.processed / currentJob.value.total * 100) : 0)
const now = ref(Date.now())
let clock: ReturnType<typeof setInterval> | null = null
const elapsedSeconds = computed(() => currentJob.value ? jobElapsedSeconds(currentJob.value, now.value) : null)
const elapsed = computed(() => elapsedSeconds.value === null ? null : formatJobDuration(elapsedSeconds.value))
const secondsPerNotice = computed(() => currentJob.value?.status === 'completed' && elapsedSeconds.value !== null && currentJob.value.total > 0
  ? (elapsedSeconds.value / currentJob.value.total).toFixed(3) : null)

function acceptZip(file: UploadFile, target: 'html' | 'attachment'): void {
  const raw = file.raw
  if (!raw) return
  if (!raw.name.toLowerCase().endsWith('.zip')) { ElMessage.error('仅允许选择 ZIP 文件'); return }
  if (target === 'html') htmlFile.value = raw
  else attachmentFile.value = raw
}
function clearFile(target: 'html' | 'attachment'): void { if (target === 'html') htmlFile.value = null; else attachmentFile.value = null }
async function submit(): Promise<void> {
  if (!(await formRef.value?.validate().catch(() => false))) return
  if (!htmlFile.value) { ElMessage.warning('请选择 HTML 外层 ZIP'); return }
  uploading.value = true
  uploadPercent.value = 0
  try {
    const result = await uploadBatch({ ...form, html_zip: htmlFile.value, ...(attachmentFile.value ? { attachment_zip: attachmentFile.value } : {}) }, (value) => { uploadPercent.value = value })
    ElMessage.success(`上传已受理，共 ${result.html_count} 篇公告`)
    jobStore.startPolling(result.job_id)
    await batchStore.loadBatches()
    await loadManagementBatches()
  } catch (reason) { ElMessage.error(getErrorMessage(reason)) }
  finally { uploading.value = false }
}
async function activate(id: number): Promise<void> {
  try { await batchStore.activateBatch(id); await loadManagementBatches(); ElMessage.success('当前批次已切换') }
  catch (reason) { ElMessage.error(getErrorMessage(reason)) }
}
async function loadManagementBatches(): Promise<void> {
  const request = ++managementRequest
  try {
    const batches = await listBatches(true)
    if (request === managementRequest) managementBatches.value = batches
  } catch (reason) {
    if (request === managementRequest) ElMessage.error(getErrorMessage(reason))
  }
}
async function changeVisibility(batch: Batch): Promise<void> {
  if (!batch.is_hidden) {
    try {
      await ElMessageBox.confirm(`隐藏“${batch.name}”？数据和文件会保留，可随时恢复显示。`, '隐藏批次', { type: 'warning', confirmButtonText: '隐藏', cancelButtonText: '取消' })
    } catch { return }
  }
  visibilityId.value = batch.id
  try {
    await setBatchVisibility(batch.id, !batch.is_hidden)
    await Promise.all([batchStore.loadBatches(), loadManagementBatches()])
    ElMessage.success(batch.is_hidden ? '批次已恢复显示' : '批次已隐藏，数据仍保留')
  } catch (reason) { ElMessage.error(getErrorMessage(reason)) }
  finally { visibilityId.value = null }
}
async function exportXlsx(id: number): Promise<void> {
  exportingId.value = id
  try { await downloadXlsx(id); ElMessage.success('标准 XLSX 下载已开始') }
  catch (reason) { ElMessage.error(getErrorMessage(reason)) }
  finally { exportingId.value = null }
}
// This list includes hidden batches and is separate from the layout's batch store.
watch([() => currentJob.value?.id, () => currentJob.value?.status], ([, status]) => {
  if (status === 'completed' || status === 'failed') void loadManagementBatches()
})
onMounted(() => { clock = setInterval(() => { now.value = Date.now() }, 1000); void loadManagementBatches() })
onBeforeUnmount(() => { managementRequest += 1; if (clock) clearInterval(clock) })
</script>

<template>
  <div class="page-grid">
    <PageHeader title="数据接入" description="创建处理批次、上传官方外层 ZIP，并在同一页面跟踪进度、管理批次和下载标准 XLSX。" :icon="UploadFilled" eyebrow="Data ingestion" />
    <SectionCard title="创建处理批次" description="浏览器只负责上传文件，不会解压或读取 ZIP 内容。" :icon="UploadFilled">
      <el-form ref="formRef" :model="form" :rules="rules" label-position="top">
        <div class="filter-row" style="margin-bottom:16px">
          <el-form-item label="批次名称" prop="name" class="field"><el-input v-model="form.name" placeholder="例如：决赛评测批次" maxlength="80" /></el-form-item>
          <el-form-item label="批次类型" class="field"><el-select v-model="form.batch_type" style="width:100%"><el-option label="用户批次" value="user" /><el-option label="评测批次" value="evaluation" /><el-option label="基准批次" value="baseline" /></el-select></el-form-item>
        </div>
        <div class="upload-grid">
          <div class="upload-tile">
            <div><span class="upload-tile__icon"><Files /></span><strong>HTML 外层 ZIP · 必选</strong><p>包含与官方结构一致的公告 HTML 文件</p>
              <el-upload :auto-upload="false" :show-file-list="false" accept=".zip" @change="(file: UploadFile) => acceptZip(file, 'html')"><el-button style="margin-top:12px">选择或重选文件</el-button></el-upload>
              <div v-if="htmlFile" class="selected-file"><span>{{ htmlFile.name }} · {{ formatFileSize(htmlFile.size) }}</span><el-button link type="danger" @click="clearFile('html')">移除</el-button></div>
            </div>
          </div>
          <div class="upload-tile">
            <div><span class="upload-tile__icon"><Files /></span><strong>附件外层 ZIP · 可选</strong><p>未提供附件时仍可仅处理 HTML 原文</p>
              <el-upload :auto-upload="false" :show-file-list="false" accept=".zip" @change="(file: UploadFile) => acceptZip(file, 'attachment')"><el-button style="margin-top:12px">选择或重选文件</el-button></el-upload>
              <div v-if="attachmentFile" class="selected-file"><span>{{ attachmentFile.name }} · {{ formatFileSize(attachmentFile.size) }}</span><el-button link type="danger" @click="clearFile('attachment')">移除</el-button></div>
            </div>
          </div>
        </div>
        <div style="display:flex;justify-content:flex-end;margin-top:18px"><el-button type="primary" size="large" :loading="uploading" :disabled="!htmlFile" @click="submit"><el-icon><UploadFilled /></el-icon>上传并开始处理</el-button></div>
      </el-form>
      <el-progress v-if="uploading" :percentage="uploadPercent" :stroke-width="10" style="margin-top:16px" />
    </SectionCard>

    <SectionCard v-if="currentJob" :title="`处理任务 #${currentJob.id}`" :description="`批次 ID ${currentJob.batch_id}`">
      <template #actions><StatusTag :status="currentJob.status" /></template>
      <el-alert v-if="networkError" type="warning" :closable="false" :title="networkError" show-icon style="margin-bottom:16px" />
      <WorkflowStepper :status="currentJob.status" :current-stage="currentJob.current_stage" />
      <div class="progress-meta"><span>当前阶段：{{ formatStage(currentJob.current_stage) }}</span><span>已处理 {{ currentJob.processed }} / {{ currentJob.total }}，失败 {{ currentJob.failed }}</span></div>
      <el-progress :percentage="progress" :status="currentJob.status === 'failed' ? 'exception' : currentJob.status === 'completed' ? 'success' : undefined" />
      <div class="progress-meta"><span>总体进度按已处理公告数计算；阶段图仅显示当前流程状态。</span><span v-if="elapsed">导入完成至{{ currentJob.finished_at ? '任务结束' : '现在' }}：{{ elapsed }}<template v-if="secondsPerNotice"> · {{ secondsPerNotice }} 秒/篇</template></span></div>
      <p v-if="elapsed" class="progress-note">计时包含附件解析、OCR、抽取和入库，不包含浏览器上传时间。</p>
      <el-alert v-if="currentJob.error" type="error" :closable="false" :title="currentJob.error" show-icon style="margin-top:14px" />
      <el-alert v-else-if="currentJob.status === 'completed' && currentJob.failed" type="warning" :closable="false" :title="`任务已完成，但有 ${currentJob.failed} 条记录处理失败；成功结果仍可查询和导出。`" show-icon style="margin-top:14px" />
    </SectionCard>

    <SectionCard title="处理与批次管理" description="隐藏仅影响网站列表，不删除结果或上传文件；切换批次后，查询仍按 batch_id 隔离。" :icon="Files">
      <div style="display:flex;justify-content:flex-end;margin-bottom:12px"><el-switch v-model="showHidden" active-text="显示已隐藏批次" /></div>
      <el-table :data="displayedBatches" empty-text="暂无可见批次，请先完成上传或开启显示已隐藏批次">
        <el-table-column prop="name" label="批次名称" min-width="240" show-overflow-tooltip />
        <el-table-column label="类型" width="120"><template #default="scope"><StatusTag :batch-type="scope.row.batch_type" /></template></el-table-column>
        <el-table-column label="处理状态" width="130"><template #default="scope"><StatusTag :status="scope.row.status" /></template></el-table-column>
        <el-table-column label="当前批次" width="130"><template #default="scope"><el-tag v-if="scope.row.id === activeBatchId" type="success" effect="plain">当前使用</el-tag><span v-else-if="scope.row.is_hidden">已隐藏</span><el-button v-else link type="primary" @click="activate(scope.row.id)">设为当前</el-button></template></el-table-column>
        <el-table-column label="标准结果" width="170" align="right"><template #default="scope"><el-tooltip :disabled="scope.row.status === 'completed'" content="处理完成后可下载"><span><el-button type="primary" plain :loading="exportingId === scope.row.id" :disabled="scope.row.status !== 'completed'" @click="exportXlsx(scope.row.id)"><el-icon><Download /></el-icon>下载 XLSX</el-button></span></el-tooltip></template></el-table-column>
        <el-table-column label="显示管理" width="110" align="right"><template #default="scope"><el-button link :type="scope.row.is_hidden ? 'primary' : 'danger'" :loading="visibilityId === scope.row.id" :disabled="!scope.row.is_hidden && (scope.row.id === activeBatchId || ['queued', 'processing'].includes(scope.row.status))" @click="changeVisibility(scope.row)">{{ scope.row.is_hidden ? '恢复显示' : '隐藏' }}</el-button></template></el-table-column>
      </el-table>
    </SectionCard>
  </div>
</template>
