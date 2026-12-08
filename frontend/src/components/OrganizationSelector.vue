<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { suggestOrganizations } from '@/api/resources'
import { getErrorMessage } from '@/api/client'
import type { OrganizationSuggestion } from '@/types/api'

const props = withDefaults(defineProps<{ batchId: number; type?: string; modelValue: OrganizationSuggestion | null; placeholder?: string }>(), { placeholder: '输入主体名称检索' })
const emit = defineEmits<{ 'update:modelValue': [value: OrganizationSuggestion | null] }>()
const loading = ref(false); const options = ref<OrganizationSuggestion[]>([])
let timer: ReturnType<typeof setTimeout> | null = null; let controller: AbortController | null = null
function query(value: string): void {
  if (timer) clearTimeout(timer); controller?.abort(); options.value = []
  if (value.length < 1) return
  timer = setTimeout(async () => {
    const requestController = new AbortController()
    controller = requestController
    loading.value = true
    try { options.value = (await suggestOrganizations(props.batchId, value, props.type, 20, requestController.signal)).items }
    catch (reason) { if (!requestController.signal.aborted) ElMessage.error(getErrorMessage(reason)) }
    finally { loading.value = false }
  }, 300)
}
function select(id: number): void { emit('update:modelValue', options.value.find((item) => item.id === id) ?? null) }
onBeforeUnmount(() => { if (timer) clearTimeout(timer); controller?.abort() })
</script>
<template>
  <el-select :model-value="modelValue?.id" filterable remote clearable :remote-method="query" :loading="loading" :placeholder="placeholder" style="width: 100%" @change="select" @clear="emit('update:modelValue', null)">
    <el-option v-for="option in options" :key="option.id" :label="option.name" :value="option.id"><span>{{ option.name }}</span><el-tag size="small" effect="plain" class="org-type">{{ option.type }}</el-tag></el-option>
  </el-select>
</template>
