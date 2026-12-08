<script setup lang="ts">
import { storeToRefs } from 'pinia'
import { UploadFilled } from '@element-plus/icons-vue'
import { useBatchStore } from '@/stores/batch'
import EmptyGuide from '@/components/EmptyGuide.vue'
const store = useBatchStore()
const { activeBatchId, loading, error } = storeToRefs(store)
</script>
<template>
  <div v-if="loading" class="state-box" role="status"><el-skeleton :rows="5" animated /></div>
  <el-result v-else-if="error" icon="error" title="批次加载失败" :sub-title="error"><template #extra><el-button type="primary" @click="store.loadBatches()">重试</el-button></template></el-result>
  <slot v-else-if="activeBatchId" :batch-id="activeBatchId" />
  <EmptyGuide v-else title="尚未选择数据批次" description="依赖业务数据的页面需要先选择已有批次，或上传文件创建新的处理批次。" :icon="UploadFilled" action-text="前往数据接入" @action="$router.push('/data-access')" />
</template>
