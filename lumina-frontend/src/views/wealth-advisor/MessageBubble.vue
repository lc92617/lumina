<script setup lang="ts">
import './answer.scss'
import { ref, computed } from 'vue'
import WorkbenchAnswer from './WorkbenchAnswer.vue'
import { CopyDocument, RefreshRight, ChatDotRound, CircleClose, Document } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { parseThink } from './think'
import type { Message } from './useChat'
const props = defineProps<{ message: Message; last: boolean; busy: boolean; workbench?: boolean }>()
defineEmits(['retry'])
const parsed = computed(() => parseThink(props.message.content))
const hasBody = computed(() => Boolean(parsed.value.body?.trim()))
const streaming = computed(() => props.busy && props.last)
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
  <div v-if="message.role === 'user'" class="question" :class="{ prompt: workbench }">
    {{ message.content }}
  </div>
  <div v-else-if="streaming && !message.content && !message.tools?.length" class="typing" role="status">
    <i /><i /><i />慧投正在整理资料…
  </div>
  <article v-else class="reply" :class="{ 'workbench-reply': workbench }">
    <div class="reply-head">
      <el-icon><ChatDotRound /></el-icon>
      <b>慧投 AI</b><span>投研增强 · 仅供参考</span>
    </div>
    <div class="ai-body">
      <details class="tool-fail" v-for="tool in message.tools" :key="tool.id">
        <summary>
          {{ tool.label || '数据源' }}
          <span class="badge" :class="{ failed: tool.status === '失败', success: tool.status === '完成' }">{{
            tool.status
          }}</span>
        </summary>
        <p>
          {{
            tool.status === '失败'
              ? '暂未获取到数据，请稍后重试。'
              : tool.status === '完成'
                ? '已获取数据。'
                : tool.status
          }}
        </p>
      </details>
      <details v-if="parsed.thinking || parsed.thinkingStreaming">
        <summary>{{ parsed.thinkingStreaming ? '思考中…' : '思考过程' }}</summary>
        <pre>{{ parsed.thinking }}</pre>
      </details>
      <WorkbenchAnswer v-if="hasBody" :text="parsed.body" :streaming="streaming" />
      <div v-if="message.error" class="state callout callout-err" role="alert">
        <CircleClose />本次请求未能完成，请稍后重试。
      </div>
      <div v-else-if="!streaming && !hasBody" class="state callout callout-info">
        <Document />未获取到有效内容，可换个问法或指定数据来源重试。
      </div>
      <small v-if="streaming" role="status">正在生成…</small>
    </div>
    <div v-if="!streaming" class="reply-foot">
      <button v-if="hasBody" @click="copy">
        <el-icon><CopyDocument /></el-icon>复制
      </button>
      <button :disabled="busy" @click="$emit('retry')">
        <el-icon><RefreshRight /></el-icon>重试
      </button>
      <el-dropdown v-if="hasBody" trigger="click">
        <button aria-label="更多回复操作">···</button>
        <template #dropdown
          ><el-dropdown-menu>
            <el-dropdown-item @click="download">下载 Markdown</el-dropdown-item>
            <el-dropdown-item v-for="n in [1, -1]" :key="n" @click="feedback = feedback === n ? 0 : n"
              >{{ feedback === n ? '✓ ' : '' }}{{ n === 1 ? '有用' : '无用' }}</el-dropdown-item
            >
          </el-dropdown-menu></template
        >
      </el-dropdown>
      <span
        >内容由 AI 生成，不构成投资建议<template v-if="message.completedAt">
          · {{ new Date(message.completedAt).toLocaleString('zh-CN', { hour12: false }) }}</template
        ></span
      >
    </div>
  </article>
</template>
