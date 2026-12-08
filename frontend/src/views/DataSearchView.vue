<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Search } from '@element-plus/icons-vue'
import PageHeader from '@/components/PageHeader.vue'
import ProjectListView from '@/views/ProjectListView.vue'
import ItemListView from '@/views/ItemListView.vue'

type SearchTab = 'projects' | 'items'
const route = useRoute()
const router = useRouter()
const validTabs: SearchTab[] = ['projects', 'items']
const activeTab = computed<SearchTab>({
  get: () => validTabs.includes(route.query.tab as SearchTab) ? route.query.tab as SearchTab : 'projects',
  set: (value) => { void router.replace({ query: { ...route.query, tab: value } }) },
})
</script>

<template>
  <div class="page-grid">
    <PageHeader title="数据检索" description="在当前批次内检索采购项目与结构化标的，查看七字段、采购包和来源证据。" :icon="Search" eyebrow="Search workspace" />
    <el-tabs v-model="activeTab" class="workspace-tabs"><el-tab-pane label="项目检索" name="projects"><ProjectListView /></el-tab-pane><el-tab-pane label="标的检索" name="items"><ItemListView /></el-tab-pane></el-tabs>
  </div>
</template>
