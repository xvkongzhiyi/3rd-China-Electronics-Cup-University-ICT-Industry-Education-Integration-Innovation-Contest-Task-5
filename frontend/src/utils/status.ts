import type { BatchType, JobStatus } from '@/types/api'

export const jobStatusLabel: Record<JobStatus, string> = {
  created: '已创建',
  queued: '等待处理',
  processing: '处理中',
  completed: '已完成',
  failed: '处理失败',
}

export const batchTypeLabel: Record<BatchType, string> = {
  baseline: '基准批次',
  evaluation: '评测批次',
  user: '用户批次',
}

const stageLabels: Record<string, string> = {
  upload: '上传文件',
  uploaded: '上传完成',
  parse: '文档解析',
  parsing: '文档解析',
  extract: '实体抽取',
  extracting: '实体抽取',
  validate: '数据校验',
  validating: '数据校验',
  model: '关系建模',
  modeling: '关系建模',
  complete: '查询就绪',
  completed: '查询就绪',
  '文档解析': '文档解析',
  '附件解析': '附件解析',
  '模型抽取': '实体抽取',
  '数据校验': '数据校验',
  '关系建模': '关系建模',
  '完成': '查询就绪',
}

export function formatStage(stage: string | null): string {
  if (!stage) return '等待阶段信息'
  return stageLabels[stage] ?? stage.replaceAll('_', ' ')
}
