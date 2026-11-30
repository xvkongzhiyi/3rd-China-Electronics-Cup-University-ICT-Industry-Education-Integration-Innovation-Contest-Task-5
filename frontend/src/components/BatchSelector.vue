<script setup lang="ts">
import { storeToRefs } from 'pinia'
import { ElMessage } from 'element-plus'
import { useBatchStore } from '@/stores/batch'
import { getErrorMessage } from '@/api/client'
import StatusTag from '@/components/StatusTag.vue'
const store = useBatchStore()
const { batches, activeBatchId, loading } = storeToRefs(store)
async function change(value: number): Promise<void> { try { await store.activateBatch(value); ElMessage.success('当前批次已切换') } catch (error) { ElMessage.error(getErrorMessage(error)) } }
</script>
<template>
  <div class="batch-selector">
    <span class="batch-label">当前批次</span>
    <el-select :model-value="activeBatchId" :loading="loading" placeholder="请选择批次" style="width: 230px" @change="change">
      <el-option v-for="batch in batches" :key="batch.id" :label="batch.name" :value="batch.id">
        <span>{{ batch.name }}</span><StatusTag class="batch-tag" :batch-type="batch.batch_type" />
      </el-option>
    </el-select>
  </div>
</template>
