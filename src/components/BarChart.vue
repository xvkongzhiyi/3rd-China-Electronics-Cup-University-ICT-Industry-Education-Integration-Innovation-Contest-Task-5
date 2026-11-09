<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts/core'
import { BarChart } from 'echarts/charts'
import { GridComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
echarts.use([BarChart, GridComponent, TooltipComponent, CanvasRenderer])
const props = withDefaults(defineProps<{ labels: string[]; values: number[]; valueFormatter?: (value: number) => string; color?: string }>(), { color: '#a6192e' })
const root = ref<HTMLElement | null>(null); let chart: echarts.ECharts | null = null; let resizeFrame = 0
const empty = computed(() => props.labels.length === 0)
function render(): void { if (!root.value || empty.value) return; chart ||= echarts.init(root.value); chart.setOption({ animationDuration: 250, grid: { left: 18, right: 32, top: 10, bottom: 16, containLabel: true }, tooltip: { trigger: 'axis', formatter: (params: unknown) => { const first = (params as Array<{ name: string; value: number }>)[0]; return first ? `${first.name}<br/>${props.valueFormatter?.(first.value) ?? first.value}` : '' } }, xAxis: { type: 'value' }, yAxis: { type: 'category', data: props.labels, axisLabel: { width: 150, overflow: 'truncate' } }, series: [{ type: 'bar', data: props.values, itemStyle: { color: props.color, borderRadius: [0, 4, 4, 0] } }] }) }
function resize(): void { cancelAnimationFrame(resizeFrame); resizeFrame = requestAnimationFrame(() => chart?.resize()) }
watch(() => [props.labels, props.values], () => void nextTick(render), { deep: true })
onMounted(() => { render(); window.addEventListener('resize', resize) }); onBeforeUnmount(() => { window.removeEventListener('resize', resize); cancelAnimationFrame(resizeFrame); chart?.dispose() })
</script>
<template><el-empty v-if="empty" description="暂无可视化数据" /><div v-else ref="root" class="bar-chart" role="img" aria-label="统计柱状图" /></template>
