<script setup lang="ts">
import { computed } from 'vue'
import { Check, DocumentChecked, Files, Search, Share, UploadFilled } from '@element-plus/icons-vue'
import type { JobStatus } from '@/types/api'

const props = defineProps<{ status?: JobStatus; currentStage?: string | null }>()
const steps = [
  { title: '上传文件', description: '接收 HTML 与附件', icon: UploadFilled },
  { title: '文档解析', description: '解析正文和文档', icon: Files },
  { title: '实体抽取', description: '提取项目与标的', icon: Search },
  { title: '数据校验', description: '保留空值和证据', icon: DocumentChecked },
  { title: '关系建模', description: '建立主体关联', icon: Share },
  { title: '查询分析', description: '检索、洞察与导出', icon: Check },
]
const active = computed(() => {
  if (props.status === 'completed') return steps.length
  if (props.status === 'created' || props.status === 'queued') return 1
  const stage = (props.currentStage || '').toLowerCase()
  if (stage.includes('关系') || stage.includes('model')) return 5
  if (stage.includes('校验') || stage.includes('valid')) return 4
  if (stage.includes('抽取') || stage.includes('extract')) return 3
  if (stage.includes('解析') || stage.includes('parse')) return 2
  return props.status === 'processing' ? 2 : 0
})
</script>

<template>
  <div class="workflow-stepper" :class="{ 'workflow-stepper--failed': status === 'failed' }">
    <div v-for="(step, index) in steps" :key="step.title" class="workflow-step" :class="{ 'is-complete': index < active, 'is-active': index === active && active < steps.length }">
      <div class="workflow-step__rail"><span class="workflow-step__dot"><component :is="step.icon" /></span></div>
      <strong>{{ step.title }}</strong>
      <small>{{ step.description }}</small>
    </div>
  </div>
</template>
