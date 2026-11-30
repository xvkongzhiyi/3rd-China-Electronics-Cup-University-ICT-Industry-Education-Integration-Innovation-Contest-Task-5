<script setup lang="ts">
import { computed, ref } from 'vue'
import OrganizationSelector from './OrganizationSelector.vue'
import type { OrganizationSuggestion } from '@/types/api'
import { addUniqueOrganization, hasValidOrganizationSet } from '@/utils/organizations'
const props = defineProps<{ batchId: number; modelValue: OrganizationSuggestion[] }>()
const emit = defineEmits<{ 'update:modelValue': [value: OrganizationSuggestion[]] }>()
const candidate = ref<OrganizationSuggestion | null>(null)
const validationMessage = computed(() => hasValidOrganizationSet(props.modelValue) ? '' : '至少选择两个不同主体')
function add(): void { emit('update:modelValue', addUniqueOrganization(props.modelValue, candidate.value)); candidate.value = null }
function remove(id: number): void { emit('update:modelValue', props.modelValue.filter((x) => x.id !== id)) }
</script>
<template>
  <div class="multi-org">
    <div class="multi-org-input"><OrganizationSelector v-model="candidate" :batch-id="batchId" type="supplier" /><el-button @click="add">添加</el-button></div>
    <div class="tag-list"><el-tag v-for="item in modelValue" :key="item.id" closable @close="remove(item.id)">{{ item.name }}</el-tag></div>
    <div v-if="validationMessage" class="validation-hint">{{ validationMessage }}</div>
  </div>
</template>
