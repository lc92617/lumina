<script setup lang="ts">
import { ref, onUnmounted, watch, nextTick } from 'vue'
import { ElMessageBox } from 'element-plus'
import { pilot, stream, errorText, type Widget } from '@/api/modules/pilot'
import AnswerChart from './AnswerChart.vue'
import MessageBubble from '../MessageBubble.vue'
import type { Message } from '../useChat'
const props = defineProps<{ symbol?: string; visit?: string }>()
const status = ref('')
const rows = ref<(Message & { charts?: Widget[] })[]>([]),
  input = ref(''),
  busy = ref(false),
  error = ref(''),
  search = ref(false),
  box = ref<HTMLElement>()
let request = new AbortController()
onUnmounted(() => request.abort())
if (!props.symbol) {
  busy.value = true
  pilot<Message[]>('/chat/api/history', 'GET', undefined, request.signal)
    .then((data) => (rows.value = data))
    .catch((e) => (error.value = errorText(e)))
    .finally(() => (busy.value = false))
}
watch(
  () => [rows.value.length, rows.value.at(-1)?.content],
  () =>
    nextTick(() => {
      if (box.value) box.value.scrollTop = box.value.scrollHeight
    }),
)
async function send(text: string) {
  if (!text.trim() || busy.value) return
  const controller = (request = new AbortController())
  input.value = ''
  error.value = ''
  busy.value = true
  rows.value.push({ role: 'user', content: text }, { role: 'assistant', content: '' })
  const answer = rows.value[rows.value.length - 1]
  try {
    await stream(
      props.symbol ? '/diagnosis/api/report-ai/ask-stream/' + props.symbol : '/chat/api/send_stream',
      props.symbol ? { question: text, use_search: search.value } : { message: text },
      controller.signal,
      (event) => {
        if (event.type === 'status') status.value = event.msg || event.message || ''
        if (event.type === 'chart' && event.chart) (answer.charts ??= []).push(event.chart)
        if (event.type === 'chunk') {
          status.value = ''
          answer.content += event.text || ''
        }
        if (event.type === 'done' && event.answer) answer.content = event.answer
      },
      props.visit,
    )
    if (!answer.content) answer.content = '未收到回答，请重试'
  } catch (e) {
    answer.content += controller.signal.aborted ? '（已停止）' : errorText(e)
  } finally {
    status.value = ''
    busy.value = false
  }
}
function retry() {
  if (busy.value || rows.value.at(-2)?.role !== 'user') return
  const [question] = rows.value.splice(-2)
  void send(question.content)
}
async function clear() {
  if (!(await ElMessageBox.confirm('清空本人的慧投 AI 对话历史？').catch(() => false))) return
  try {
    await pilot('/chat/api/clear', 'POST')
    rows.value = []
  } catch (e) {
    error.value = errorText(e)
  }
}
</script>
<template>
  <section class="panel">
    <div class="row">
      <b>慧投 AI {{ symbol }}</b
      ><el-checkbox v-if="symbol" v-model="search">联网搜索</el-checkbox
      ><el-button v-else link :disabled="busy" @click="clear">清空记录</el-button>
    </div>
    <el-alert v-if="error" type="error" :title="error" />
    <div ref="box" class="answers">
      <p v-if="!rows.length" class="muted">
        {{ symbol ? '结合当前报告提问' : '结合你的持仓和投资偏好提问' }}
      </p>
      <template v-for="(m, i) in rows" :key="i">
        <MessageBubble :message="m" :busy="busy" :last="i === rows.length - 1" @retry="retry" />
        <AnswerChart v-for="(chart, k) in m.charts" :key="k" :widget="chart" />
      </template>
      <small>{{ status }}</small>
    </div>
    <div v-if="symbol" class="row">
      <el-button
        v-for="q in ['持仓怎么处理？', '主要风险有哪些？', '是否需要考虑换股？']"
        :key="q"
        text
        size="small"
        :disabled="busy"
        @click="send(q)"
        >{{ q }}</el-button
      >
    </div>
    <form class="row" @submit.prevent="send(input.trim())">
      <el-input
        v-model="input"
        maxlength="500"
        style="flex: 1"
        placeholder="输入问题"
        :disabled="busy"
      /><el-button v-if="busy" @click="request.abort()">停止</el-button
      ><el-button v-else type="primary" native-type="submit" :disabled="!input.trim()">发送</el-button>
    </form>
  </section>
</template>
<style scoped>
.answers {
  overflow: auto;
  max-height: 50vh;
  margin: 12px 0;
}
</style>
