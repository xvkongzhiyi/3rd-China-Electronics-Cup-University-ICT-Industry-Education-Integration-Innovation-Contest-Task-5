<script setup lang="ts">
import { computed } from 'vue'
import { formatFen } from '@/utils/format'
const props = withDefaults(defineProps<{ value: number | null; unit?: 'yuan' | 'wan' }>(), { unit: 'yuan' })
const text = computed(() => formatFen(props.value, props.unit))
</script>
<template><span class="amount-text">{{ text }}</span></template>
