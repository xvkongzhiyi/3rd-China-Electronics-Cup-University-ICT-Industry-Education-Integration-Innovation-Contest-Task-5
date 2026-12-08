<script setup lang="ts">defineProps<{ definition: string; queryMs: number }>()</script>
<template><el-alert class="metric-header" type="warning" :closable="false"><template #title><strong>统计口径</strong> · {{ definition }} <el-tag size="small" effect="plain">查询 {{ queryMs }} ms</el-tag></template></el-alert></template>
