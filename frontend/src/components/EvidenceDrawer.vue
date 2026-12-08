<script setup lang="ts">
import { ref, watch } from 'vue'
import { getEvidence } from '@/api/resources'
import { getErrorMessage } from '@/api/client'
import type { Evidence } from '@/types/api'
import AsyncState from './AsyncState.vue'
import { displayNullable } from '@/utils/format'
const props = defineProps<{ modelValue: boolean; evidenceId: number | null }>()
const emit = defineEmits<{ 'update:modelValue': [value: boolean] }>()
const loading = ref(false); const error = ref<string | null>(null); const evidence = ref<Evidence | null>(null)
let request = 0
async function load(): Promise<void> {
  if (!props.evidenceId) return
  const current = ++request
  loading.value = true; error.value = null; evidence.value = null
  try {
    const next = await getEvidence(props.evidenceId)
    if (current === request) evidence.value = next
  } catch (e) {
    if (current === request) error.value = getErrorMessage(e)
  } finally {
    if (current === request) loading.value = false
  }
}
watch(() => [props.modelValue, props.evidenceId], ([open]) => { if (open) void load(); else request += 1 })
</script>
<template>
  <el-drawer :model-value="modelValue" title="来源证据" size="520px" @close="emit('update:modelValue', false)">
    <AsyncState :loading="loading" :error="error" :empty="!evidence" @retry="load">
      <el-descriptions v-if="evidence" :column="2" border>
        <el-descriptions-item v-if="evidence.filename" label="源文件" :span="2">{{ evidence.filename }}</el-descriptions-item>
        <el-descriptions-item label="文档 ID">{{ evidence.document_id }}</el-descriptions-item><el-descriptions-item label="页码">{{ displayNullable(evidence.page_no) }}</el-descriptions-item>
        <el-descriptions-item label="表格/行">{{ displayNullable(evidence.table_no) }} / {{ displayNullable(evidence.row_no) }}</el-descriptions-item><el-descriptions-item label="DOM 路径">{{ displayNullable(evidence.dom_path) }}</el-descriptions-item>
      </el-descriptions>
      <img v-if="evidence?.image_url" :src="evidence.image_url" class="evidence-image" alt="原始证据页" />
      <pre v-if="evidence" class="evidence-text">{{ evidence.text }}</pre>
    </AsyncState>
  </el-drawer>
</template>
<style scoped>
.evidence-image { display: block; width: 100%; height: auto; margin-top: 12px; }
</style>
