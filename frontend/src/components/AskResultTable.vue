<script setup lang="ts">
import { computed } from 'vue'
import type { AskTable } from '@/api/ask'
import BarChart from '@/components/BarChart.vue'
import { displayNullable, formatFen } from '@/utils/format'

const props = defineProps<{ result: AskTable }>()
const chartColumn = computed(() => props.result.columns.find(column => column.key === props.result.chart?.value_key))
const isMoneyChart = computed(() => chartColumn.value?.kind === 'money')
const points = computed(() => {
  const axis = props.result.chart
  if (!axis) return []
  return props.result.rows.flatMap(row => {
    const metric = row[axis.value_key]
    const label = row[axis.label_key]
    return typeof metric === 'number' && typeof label === 'string'
      ? [{ label, metric: isMoneyChart.value ? metric / 100 : metric }]
      : []
  }).slice(0, 12).reverse()
})
function format(value: string | number | null | undefined, kind: AskTable['columns'][number]['kind']): string {
  if (typeof value !== 'number') return displayNullable(value)
  return kind === 'money' ? formatFen(value) : value.toLocaleString('zh-CN')
}
function formatChart(value: number): string {
  return isMoneyChart.value ? formatFen(Math.round(value * 100)) : format(value, 'count')
}
</script>

<template>
  <section class="ask-result-section" :aria-label="result.title">
    <div class="ask-table-heading">
      <h4>{{ result.title }}</h4>
      <span v-if="result.total > result.rows.length">展示 {{ result.rows.length }} / {{ result.total }} 条</span>
    </div>
    <BarChart
      v-if="points.length >= 2"
      class="ask-result-chart"
      :labels="points.map(point => point.label)"
      :values="points.map(point => point.metric)"
      :value-formatter="formatChart"
    />
    <el-table :data="result.rows" stripe empty-text="当前条件下没有记录">
      <el-table-column
        v-for="column in result.columns" :key="column.key" :prop="column.key" :label="column.label"
        :min-width="column.kind === 'text' ? 125 : 110" :align="column.kind === 'text' ? 'left' : 'right'"
        show-overflow-tooltip
      >
        <template #default="{ row }">{{ format(row[column.key], column.kind) }}</template>
      </el-table-column>
    </el-table>
  </section>
</template>

<style scoped>
.ask-result-section { margin-top: 22px; }
.ask-table-heading { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; margin-bottom: 8px; }
.ask-table-heading h4 { margin: 0; }
.ask-table-heading span { color: var(--text-secondary); font-size: 12px; }
.ask-result-chart { height: 235px; margin-bottom: 12px; }
</style>
