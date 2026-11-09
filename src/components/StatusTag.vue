<script setup lang="ts">
import { computed } from 'vue'
import type { BatchType, JobStatus } from '@/types/api'
import { batchTypeLabel, jobStatusLabel } from '@/utils/status'

const props = defineProps<{ status?: JobStatus; batchType?: BatchType }>()
const text = computed(() => props.status ? jobStatusLabel[props.status] : props.batchType ? batchTypeLabel[props.batchType] : '未知状态')
const type = computed(() => {
  if (props.batchType) return 'info'
  if (props.status === 'completed') return 'success'
  if (props.status === 'failed') return 'danger'
  if (props.status === 'queued' || props.status === 'created') return 'warning'
  return 'primary'
})
</script>

<template><el-tag :type="type" effect="light" round>{{ text }}</el-tag></template>
