<script lang="ts">
import MarkdownIt from 'markdown-it'
const md = new MarkdownIt({ html: false, breaks: true })
md.disable('image')
</script>
<script setup lang="ts">
import { ref, computed } from 'vue'
import { ElMessage } from 'element-plus'
import { parseThink } from './think'
import type { Message } from './useChat'
const props = defineProps<{ message: Message; last: boolean; busy: boolean }>()
defineEmits(['retry'])
const parsed = computed(() => parseThink(props.message.content))
const html = computed(() => md.render(parsed.value.body))
const feedback = ref(0)
async function copy() {
  try {
    await navigator.clipboard.writeText(parsed.value.body)
    ElMessage.success('已复制')
  } catch {
    ElMessage.error('复制失败，请手动复制')
  }
}
function download() {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob([parsed.value.body], { type: 'text/markdown' }))
  a.download = 'research-report-' + new Date().toISOString().slice(0, 10) + '.md'
  a.click()
  URL.revokeObjectURL(a.href)
}
</script>
<template>
  <div v-if="message.role === 'user'" class="question">{{ message.content }}</div>
  <article v-else class="glass">
    <details v-for="tool in message.tools" :key="tool.id">
      <summary>{{ tool.label }} · {{ tool.status }}</summary>
      <pre>{{ JSON.stringify(tool.args, null, 2) }}</pre>
      {{ tool.preview }}
    </details>
    <details v-if="parsed.thinking || parsed.thinkingStreaming">
      <summary>{{ parsed.thinkingStreaming ? '思考中…' : '思考过程' }}</summary>
      <pre>{{ parsed.thinking }}</pre>
    </details>
    <div v-html="html" />
    <small v-if="busy && last">正在生成…</small>
    <div v-else>
      <el-button link @click="copy">复制</el-button><el-button link @click="download">下载</el-button>
      <el-button v-if="last" link @click="$emit('retry')">重新生成</el-button>
      <el-button
        v-for="n in [1, -1]"
        :key="n"
        link
        :type="feedback === n ? 'primary' : 'default'"
        @click="feedback = feedback === n ? 0 : n"
        >{{ n === 1 ? '有用' : '无用' }}</el-button
      >
    </div>
  </article>
</template>
<style scoped lang="scss">
article,
.question {
  width: fit-content;
  max-width: 92%;
  margin: 16px 0;
  overflow-wrap: anywhere;
  line-height: 1.75;
}
.question {
  margin-left: auto;
  background: var(--lumina-primary);
  color: var(--lumina-text-on-brand);
  white-space: pre-wrap;
  padding: 12px 20px;
  border-radius: 18px 18px 4px 18px;
}
article.glass {
  padding: 16px 20px;
  overflow: auto;
}
details {
  color: var(--lumina-text-secondary);
  cursor: pointer;
}
:deep(pre) {
  padding: 12px;
  background: var(--lumina-bg-page);
  white-space: pre-wrap;
}
:deep(td),
:deep(th) {
  padding: 6px;
  border: 1px solid var(--lumina-border);
}
:deep(ul),
:deep(ol) {
  padding-left: 20px;
  list-style: revert;
}
:deep(p) {
  margin-bottom: 8px;
}
</style>
