<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { useRoute } from 'vue-router'
import { Search } from '@element-plus/icons-vue'
import { getItem, listItems } from '@/api/resources'
import { getErrorMessage } from '@/api/client'
import { useBatchStore } from '@/stores/batch'
import type { ItemDetail, LineItemSummary } from '@/types/api'
import AmountText from '@/components/AmountText.vue'
import AsyncState from '@/components/AsyncState.vue'
import BatchRequired from '@/components/BatchRequired.vue'
import EvidenceDrawer from '@/components/EvidenceDrawer.vue'
import SectionCard from '@/components/SectionCard.vue'
import { displayNullable } from '@/utils/format'

const route = useRoute()
const { activeBatchId } = storeToRefs(useBatchStore())
const filters = reactive({ q: String(route.query.q || ''), category: '', brand: '', package: '' })
const rows = ref<LineItemSummary[]>([])
const total = ref(0)
const page = ref(1)
const loading = ref(false)
const error = ref<string | null>(null)
const detailOpen = ref(false)
const detail = ref<ItemDetail | null>(null)
const detailId = ref<number | null>(null)
const detailLoading = ref(false)
const detailError = ref<string | null>(null)
const evidenceOpen = ref(false)
const conditionSummary = computed(() => Object.values(filters).filter(Boolean).join(' / ') || '全部标的')
async function load(): Promise<void> {
  if (!activeBatchId.value) return
  loading.value = true
  error.value = null
  try {
    const result = await listItems({ batch_id: activeBatchId.value, ...filters, page: page.value, size: 20 })
    rows.value = result.items
    total.value = result.total
  } catch (reason) { error.value = getErrorMessage(reason) }
  finally { loading.value = false }
}
function search(): void { page.value = 1; void load() }
function reset(): void { Object.assign(filters, { q: '', category: '', brand: '', package: '' }); search() }
async function openDetail(id: number): Promise<void> {
  detailId.value = id
  detailOpen.value = true
  detail.value = null
  detailError.value = null
  detailLoading.value = true
  try { detail.value = await getItem(id) }
  catch (reason) { detailError.value = getErrorMessage(reason) }
  finally { detailLoading.value = false }
}
watch(activeBatchId, () => { rows.value = []; total.value = 0; page.value = 1; detailOpen.value = false; void load() }, { immediate: true })
watch(() => route.query.q, (value) => { if (route.query.tab === 'items' && typeof value === 'string' && value !== filters.q) { filters.q = value; search() } })
</script>

<template>
  <BatchRequired>
    <div class="page-grid">
      <SectionCard class="filter-panel" title="标的筛选" description="组合筛选产品或服务七字段与采购包。" :icon="Search">
        <div class="filter-row">
          <div v-for="field in [['q', '产品/服务名称'], ['category', '品目'], ['brand', '品牌'], ['package', '采购包']]" :key="field[0]" class="field"><label>{{ field[1] }}</label><el-input v-model="filters[field[0] as keyof typeof filters]" clearable :placeholder="`输入${field[1]}`" @keyup.enter="search" /></div>
          <el-button type="primary" :loading="loading" @click="search"><el-icon><Search /></el-icon>检索</el-button><el-button :disabled="loading" @click="reset">重置</el-button>
        </div>
      </SectionCard>
      <SectionCard title="标的结果" description="金额均由接口返回的人民币分统一格式化；数量保留原始文本和单位。">
        <div class="result-meta"><span>共 {{ total.toLocaleString() }} 条标的</span><span>当前条件：{{ conditionSummary }}</span></div>
        <AsyncState :loading="loading" :error="error" :empty="rows.length === 0" empty-text="当前条件下没有匹配标的，可调整或重置筛选" @retry="load">
          <el-table :data="rows" table-layout="fixed">
            <el-table-column prop="product_service_name" label="产品/服务名称" min-width="250"><template #default="scope"><el-tooltip :content="scope.row.product_service_name"><span class="table-name">{{ scope.row.product_service_name }}</span></el-tooltip></template></el-table-column>
            <el-table-column prop="category" label="品目" width="120"><template #default="scope">{{ displayNullable(scope.row.category) }}</template></el-table-column>
            <el-table-column prop="brand" label="品牌" width="115"><template #default="scope">{{ displayNullable(scope.row.brand) }}</template></el-table-column>
            <el-table-column label="单价" width="150" align="right"><template #default="scope"><AmountText :value="scope.row.unit_price_fen" /></template></el-table-column>
            <el-table-column prop="quantity" label="数量/单位" width="115"><template #default="scope">{{ displayNullable(scope.row.quantity) }}</template></el-table-column>
            <el-table-column label="总价" width="150" align="right"><template #default="scope"><AmountText :value="scope.row.total_price_fen" /></template></el-table-column>
            <el-table-column prop="package_key" label="采购包" width="105" show-overflow-tooltip />
            <el-table-column label="操作" width="90" fixed="right"><template #default="scope"><el-button link type="primary" @click="openDetail(scope.row.id)">查看详情</el-button></template></el-table-column>
          </el-table>
          <el-pagination v-model:current-page="page" :total="total" :page-size="20" layout="total, prev, pager, next" style="margin-top:16px" @current-change="load" />
        </AsyncState>
      </SectionCard>
    </div>
    <el-drawer v-model="detailOpen" title="标的详情" size="680px">
      <AsyncState :loading="detailLoading" :error="detailError" :empty="!detail" empty-text="未找到标的详情" @retry="detailId && openDetail(detailId)">
        <template v-if="detail">
          <h3 style="margin-top:0">{{ detail.fields.product_service_name }}</h3>
          <el-divider content-position="left">七字段</el-divider>
          <el-descriptions :column="2" border>
            <el-descriptions-item label="产品/服务名称" :span="2">{{ detail.fields.product_service_name }}</el-descriptions-item>
            <el-descriptions-item label="品目">{{ displayNullable(detail.fields.category) }}</el-descriptions-item><el-descriptions-item label="品牌">{{ displayNullable(detail.fields.brand) }}</el-descriptions-item>
            <el-descriptions-item label="规格型号">{{ displayNullable(detail.fields.model) }}</el-descriptions-item><el-descriptions-item label="数量">{{ displayNullable(detail.fields.quantity_raw) }}</el-descriptions-item>
            <el-descriptions-item label="单价"><AmountText :value="detail.fields.unit_price_fen" /></el-descriptions-item><el-descriptions-item label="总价"><AmountText :value="detail.fields.total_price_fen" /></el-descriptions-item>
          </el-descriptions>
          <el-divider content-position="left">所属项目与采购包</el-divider>
          <el-descriptions :column="2" border><el-descriptions-item label="项目" :span="2">{{ detail.project.name }}</el-descriptions-item><el-descriptions-item label="公告 UUID">{{ detail.project.source_uuid }}</el-descriptions-item><el-descriptions-item label="采购包">{{ detail.package.key }} · {{ displayNullable(detail.package.name) }}</el-descriptions-item><el-descriptions-item label="记录类型">{{ detail.record_type }}</el-descriptions-item></el-descriptions>
          <el-divider content-position="left">来源证据</el-divider>
          <el-button v-if="detail.evidence_id" type="primary" @click="evidenceOpen = true">查看来源证据</el-button><span v-else style="color:var(--text-secondary)">当前记录没有可用证据 ID</span>
        </template>
      </AsyncState>
    </el-drawer>
    <EvidenceDrawer v-model="evidenceOpen" :evidence-id="detail?.evidence_id ?? null" />
  </BatchRequired>
</template>
