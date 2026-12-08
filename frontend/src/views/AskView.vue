<script setup lang="ts">
import { nextTick, ref, watch, onBeforeUnmount } from 'vue'
import { ChatDotRound, Document, Promotion, RefreshLeft, User } from '@element-plus/icons-vue'
import { storeToRefs } from 'pinia'
import { askQuestion, type AskContext, type AskResponse } from '@/api/ask'
import { getErrorMessage } from '@/api/client'
import AskResultTable from '@/components/AskResultTable.vue'
import BatchRequired from '@/components/BatchRequired.vue'
import EvidenceDrawer from '@/components/EvidenceDrawer.vue'
import PageHeader from '@/components/PageHeader.vue'
import { useBatchStore } from '@/stores/batch'

const examples = [
  '当前批次有多少个项目？',
  '按月统计成交金额',
  '中标金额前5的供应商有哪些？',
  '按采购单位统计项目数',
  '按品目统计实际成交标的',
]
const plannerLabels: Record<AskResponse['planner'], string> = {
  model: '大模型理解',
  rules: '本地规则',
  rules_fallback: '模型未返回可用口径，已使用本地规则',
  confirmed: '按已确认的查询口径',
  mock: '演示数据',
}
interface Turn {
  id: number
  question: string
  context: AskContext | null
  pending: AskContext | null
  selections: (number | null)[]
  response?: AskResponse
  error?: string
}

const { activeBatchId } = storeToRefs(useBatchStore())
const input = ref('')
const messages = ref<HTMLElement | null>(null)
const followLatest = ref(true)
const turns = ref<Turn[]>([])
const loading = ref(false)
const evidenceOpen = ref(false)
const evidenceId = ref<number | null>(null)
let context: AskContext | null = null
let controller: AbortController | null = null
let nextId = 0

function reset(): void {
  controller?.abort()
  controller = null
  context = null
  turns.value = []
  input.value = ''
  followLatest.value = true
  loading.value = false
  evidenceOpen.value = false
  evidenceId.value = null
}

async function execute(turn: Turn): Promise<void> {
  const batchId = activeBatchId.value
  if (!batchId || loading.value) return
  const request = new AbortController()
  controller = request
  turn.error = undefined
  loading.value = true
  try {
    const response = await askQuestion(turn.question, batchId, turn.context, turn.pending, turn.selections, request.signal)
    if (controller !== request || activeBatchId.value !== batchId || response.batch_id !== batchId) return
    turn.response = response
    if (response.status === 'answered') context = response.context
  } catch (error) {
    if (controller === request) turn.error = getErrorMessage(error)
  } finally {
    if (controller === request) {
      controller = null
      loading.value = false
    }
  }
}

function submit(prefill?: string): void {
  const question = (prefill ?? input.value).trim()
  if (!question || !activeBatchId.value || loading.value) return
  input.value = ''
  followLatest.value = true
  turns.value.push({ id: ++nextId, question, context, pending: null, selections: [] })
  const turn = turns.value.at(-1)
  if (turn) void execute(turn)
}

function selectEntity(turn: Turn, id: number): void {
  const answer = turn.response
  if (loading.value || turns.value.at(-1) !== turn || !answer?.context || answer.option_slot === null) return
  while (turn.selections.length <= answer.option_slot) turn.selections.push(null)
  turn.selections[answer.option_slot] = id
  turn.pending = answer.context
  void execute(turn)
}

function openEvidence(id: number): void {
  evidenceId.value = id
  evidenceOpen.value = true
}

function handleEnter(event: KeyboardEvent): void {
  if (event.isComposing || event.shiftKey) return
  event.preventDefault()
  submit()
}

function trackScroll(): void {
  const area = messages.value
  if (area) followLatest.value = area.scrollHeight - area.scrollTop - area.clientHeight < 80
}

function scrollToLatest(): void {
  followLatest.value = true
  messages.value?.scrollTo({ top: messages.value.scrollHeight, behavior: 'instant' })
}

watch(() => [turns.value.length, loading.value], async () => {
  await nextTick()
  if (followLatest.value) scrollToLatest()
})
watch(activeBatchId, reset, { flush: 'sync' })
onBeforeUnmount(() => controller?.abort())
</script>

<template>
  <div class="ask-page">
    <PageHeader title="智能问数" description="用一句话查询采购项目、成交金额与供应商关系。" :icon="ChatDotRound">
      <template #actions><el-button v-if="turns.length" :icon="RefreshLeft" @click="reset">新对话</el-button></template>
    </PageHeader>
    <BatchRequired>
      <section class="ask-chat" aria-label="智能问数对话">
        <div class="ask-history">
          <div ref="messages" class="ask-messages" role="region" aria-label="问数记录" tabindex="0" @scroll="trackScroll">
            <div v-if="!turns.length" class="ask-welcome">
              <span class="ask-welcome-icon"><ChatDotRound /></span>
              <h3>今天想了解哪些采购数据？</h3>
              <p>向当前批次提问，也可以从下面的问题开始。</p>
              <div class="ask-examples">
                <button v-for="example in examples" :key="example" type="button" @click="submit(example)">{{ example }}</button>
              </div>
            </div>
            <div v-else class="ask-turns">
              <article v-for="turn in turns" :key="turn.id" class="ask-turn">
                <div class="ask-message ask-message--user">
                  <div class="ask-user-bubble"><span class="ask-speaker">你</span><p>{{ turn.question }}</p></div>
                  <span class="ask-avatar ask-avatar--user" aria-hidden="true"><User /></span>
                </div>
                <div class="ask-message ask-message--assistant">
                  <span class="ask-avatar" aria-hidden="true"><ChatDotRound /></span>
                  <div class="ask-reply">
                    <span class="ask-speaker">数据助手</span>
                    <el-alert v-if="turn.error" type="error" :title="turn.error" :closable="false" show-icon />
                    <el-button v-if="turn.error && turns.at(-1) === turn" size="small" :disabled="loading" @click="execute(turn)">重试</el-button>
                    <p v-if="loading && turns.at(-1) === turn" role="status" class="ask-muted ask-thinking"><span />正在理解问题并查询当前批次…</p>
                    <template v-else-if="turn.response">
                      <p class="ask-answer" role="status">{{ turn.response.message }}</p>
                      <p class="ask-planner">{{ plannerLabels[turn.response.planner] }}<template v-if="turn.response.model_name"> · {{ turn.response.model_name }}</template></p>
                      <template v-if="turn.response.answer">
                        <details class="ask-metric">
                          <summary>查看查询口径</summary>
                          <p>{{ turn.response.interpretation }}</p>
                          <p>{{ turn.response.answer.metric_definition }}</p>
                          <span>本次查询 {{ turn.response.elapsed_ms }} ms</span>
                        </details>
                        <AskResultTable v-for="result in turn.response.answer.tables" :key="result.title" :result="result" />
                        <div v-if="turn.response.answer.sources.length" class="ask-sources">
                          <h4>抽样来源</h4>
                          <el-button v-for="source in turn.response.answer.sources" :key="source.evidence_id"
                            link :icon="Document" :title="source.filename" @click="openEvidence(source.evidence_id)">{{ source.project_name }}</el-button>
                        </div>
                      </template>
                      <div v-else-if="turns.at(-1) === turn" class="ask-options">
                        <el-button v-for="option in turn.response.options" :key="option.id" :disabled="loading" @click="selectEntity(turn, option.id)">{{ option.name }}</el-button>
                        <el-button v-for="suggestion in turn.response.suggestions" :key="suggestion" link type="primary" :disabled="loading" @click="submit(suggestion)">{{ suggestion }}</el-button>
                      </div>
                    </template>
                  </div>
                </div>
              </article>
            </div>
          </div>
          <el-button v-if="!followLatest && turns.length" class="ask-latest" round size="small" @click="scrollToLatest">回到最新消息 ↓</el-button>
        </div>
        <footer class="ask-footer">
          <form class="ask-composer" @submit.prevent="submit()">
            <label for="ask-question" class="ask-label">采购数据问题</label>
            <el-input id="ask-question" v-model="input" type="textarea" :autosize="{ minRows: 2, maxRows: 4 }"
              maxlength="240" show-word-limit resize="none" placeholder="向当前批次提问，例如：按月统计成交金额"
              @keydown.enter="handleEnter" />
            <div class="ask-composer-actions">
              <span>Enter 发送 · Shift + Enter 换行</span>
              <el-button native-type="submit" type="primary" :icon="Promotion" :loading="loading" :disabled="!input.trim()">查询</el-button>
            </div>
          </form>
          <p class="ask-hint">支持接着问“前 3 名”或“只看 2026 年 6 月”，切换批次会开启新对话。</p>
        </footer>
      </section>
      <EvidenceDrawer v-model="evidenceOpen" :evidence-id="evidenceId" />
    </BatchRequired>
  </div>
</template>

<style scoped>
.ask-page { display: flex; flex: 1; flex-direction: column; gap: 14px; min-height: 0; min-width: 0; }
.ask-page > .page-header { flex-shrink: 0; }
.ask-chat { display: flex; flex: 1; flex-direction: column; min-height: 0; min-width: 0; overflow: hidden; background: var(--el-bg-color); border: 1px solid var(--border-light); border-radius: 16px; box-shadow: var(--shadow-card); }
.ask-history { position: relative; flex: 1; min-height: 0; }
.ask-messages { height: 100%; overflow-y: auto; overscroll-behavior-y: contain; scrollbar-gutter: stable; outline-offset: -3px; }
.ask-turns { display: grid; gap: 32px; width: min(100%, 960px); margin: 0 auto; padding: 30px 32px; box-sizing: border-box; }
.ask-turn { display: grid; gap: 22px; min-width: 0; }
.ask-message { display: flex; align-items: flex-start; gap: 12px; min-width: 0; }
.ask-message--user { justify-content: flex-end; }
.ask-avatar { display: grid; place-items: center; width: 32px; height: 32px; flex: 0 0 32px; border-radius: 10px; color: var(--brand-primary); background: var(--brand-primary-soft); }
.ask-avatar svg { width: 19px; height: 19px; }
.ask-avatar--user { background: var(--surface-muted); color: var(--text-secondary); }
.ask-user-bubble { max-width: 78%; padding: 12px 18px; background: var(--brand-primary-soft); border-radius: 16px 4px 16px 16px; overflow-wrap: anywhere; }
.ask-speaker { display: block; margin-bottom: 7px; color: var(--text-secondary); font-size: 12px; font-weight: 600; }
.ask-user-bubble p { margin: 0; line-height: 1.65; white-space: pre-wrap; }
.ask-reply { flex: 1; min-width: 0; padding-top: 3px; }
.ask-reply .el-alert + .el-button { margin-top: 10px; }
.ask-answer { margin: 0 0 10px; line-height: 1.75; overflow-wrap: anywhere; white-space: pre-wrap; }
.ask-planner { margin: 0 0 12px; color: var(--text-secondary); font-size: 12px; overflow-wrap: anywhere; }
.ask-metric { margin-top: 12px; font-size: 13px; color: var(--text-secondary); }
.ask-metric summary { cursor: pointer; }
.ask-metric p { margin: 8px 0; line-height: 1.55; }
.ask-muted { color: var(--text-secondary); font-size: 13px; line-height: 1.6; }
.ask-thinking { display: flex; align-items: center; gap: 8px; }
.ask-thinking span { width: 7px; height: 7px; border-radius: 50%; background: var(--brand-accent); animation: thinking 1.2s ease-in-out infinite; }
@keyframes thinking { 50% { opacity: .3; } }
@media (prefers-reduced-motion: reduce) { .ask-thinking span { animation: none; } }
.ask-welcome { display: flex; min-height: 100%; flex-direction: column; align-items: center; justify-content: center; max-width: 650px; margin: auto; padding: 32px 24px; box-sizing: border-box; text-align: center; }
.ask-welcome-icon { display: grid; place-items: center; width: 52px; height: 52px; border-radius: 16px; color: var(--brand-primary); background: var(--brand-primary-soft); }
.ask-welcome-icon svg { width: 28px; height: 28px; }
.ask-welcome h3 { margin: 20px 0 8px; font-size: 23px; }
.ask-welcome p { margin: 0 0 24px; color: var(--text-secondary); font-size: 13px; line-height: 1.7; }
.ask-examples { display: flex; justify-content: center; flex-wrap: wrap; gap: 10px; }
.ask-examples button { color: var(--text-regular); font: inherit; font-size: 13px; padding: 11px 15px; text-align: left; background: var(--surface-muted); border: 1px solid var(--border-light); border-radius: 10px; cursor: pointer; }
.ask-examples button:hover { border-color: var(--brand-accent); background: var(--brand-primary-softer); }
.ask-latest { position: absolute; left: 50%; bottom: 12px; transform: translateX(-50%); box-shadow: var(--shadow-card); }
.ask-footer { flex-shrink: 0; padding: 16px 28px 12px; border-top: 1px solid var(--border-light); background: var(--el-bg-color); }
.ask-composer { width: min(100%, 896px); margin: 0 auto; padding: 12px 14px; border: 1px solid var(--el-border-color); border-radius: 14px; background: var(--surface-muted); box-sizing: border-box; }
.ask-composer:focus-within { border-color: var(--brand-accent); box-shadow: 0 0 0 2px var(--brand-primary-soft); }
.ask-label { display: block; margin-bottom: 6px; color: var(--text-secondary); font-size: 12px; }
.ask-composer :deep(.el-textarea__inner) { padding: 3px 0 18px; background: transparent; box-shadow: none; }
.ask-composer :deep(.el-input__count) { right: 0; background: transparent; }
.ask-composer-actions { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-top: 8px; }
.ask-composer-actions > span { color: var(--text-secondary); font-size: 11px; }
.ask-hint { margin: 9px 0 0; color: var(--text-secondary); text-align: center; font-size: 11px; line-height: 1.5; }
.ask-options { display: flex; gap: 8px; flex-wrap: wrap; }
.ask-options .el-button { margin: 0; max-width: 100%; height: auto; min-height: 32px; white-space: normal; text-align: left; }
.ask-sources { margin-top: 18px; display: flex; flex-wrap: wrap; align-items: center; gap: 6px 14px; }
.ask-sources h4 { margin: 0; flex-basis: 100%; font-size: 12px; color: var(--text-secondary); }
.ask-sources .el-button { margin: 0; max-width: 100%; overflow: hidden; text-overflow: ellipsis; }
@media (max-width: 600px) {
  .ask-page { gap: 10px; }
  .ask-turns { padding: 20px 12px; gap: 26px; }
  .ask-message { gap: 8px; }
  .ask-avatar { width: 26px; height: 26px; flex-basis: 26px; border-radius: 8px; }
  .ask-avatar svg { width: 16px; height: 16px; }
  .ask-user-bubble { max-width: 85%; padding: 10px 12px; }
  .ask-welcome { padding: 22px 14px; }
  .ask-welcome h3 { font-size: 18px; }
  .ask-examples { gap: 8px; }
  .ask-examples button { font-size: 12px; padding: 9px 11px; }
  .ask-footer { padding: 10px 10px 8px; }
  .ask-composer { padding: 10px; }
  .ask-hint { font-size: 10px; }
}
</style>
