<script setup lang="ts">
import { computed, nextTick, shallowRef, useTemplateRef } from 'vue'
import type { InputInstance } from 'element-plus'
import { Close } from '@element-plus/icons-vue'
import { examplePrompts, trialTools, type WorkspaceTab } from './scenes'
import WorkbenchFeatures from './WorkbenchFeatures.vue'

const props = defineProps<{ allowed: WorkspaceTab[]; chatting: boolean; busy: boolean }>()
const emit = defineEmits<{ send: [message: string]; stop: []; reset: [] }>()
const editor = useTemplateRef<InputInstance>('editor')
const draft = shallowRef('')
// 引用以用户可编辑的原文为准，手动删除 @名称 时同步取消卡片选中。
const mentions = computed(() =>
  trialTools.map((tool) => tool.mention).filter((name) => draft.value.includes(name)),
)
const question = computed(() =>
  mentions.value.reduce((text, name) => text.split(name).join(''), draft.value).trim(),
)

async function fill(text: string) {
  draft.value = text
  await nextTick()
  editor.value?.focus()
  editor.value?.textarea?.scrollIntoView?.({ block: 'nearest' })
}
function reference(name: string) {
  const selected = mentions.value.includes(name) ? mentions.value : [...mentions.value, name]
  void fill([...selected, question.value].join(' '))
}
function submit() {
  if (props.busy || !question.value) return
  emit('send', draft.value.trim())
  draft.value = ''
}
function onEnter(event: KeyboardEvent) {
  if (event.isComposing) return
  event.preventDefault()
  submit()
}
</script>

<template>
  <section class="workbench" :class="{ chatting }" :role="chatting ? 'region' : 'main'" aria-label="工作台">
    <div v-if="!chatting" class="welcome">
      <img src="./pilot/stock/huitou-ai.png" width="44" height="44" alt="" />
      <h1>慧投-智能投顾 AI 助手</h1>
      <p>基于专业的金融数据与投研资讯服务能力，提供数据查询、个股及市场分析等专业支持。</p>
    </div>
    <div class="ask">
      <div v-if="mentions.length" class="mentions">
        <button
          v-for="name in mentions"
          :key="name"
          :aria-label="'移除引用 ' + name"
          @click="fill(draft.split(name).join('').trimStart())"
        >
          {{ name }} <el-icon><Close /></el-icon>
        </button>
      </div>
      <div class="composer">
        <svg width="17" height="17" viewBox="0 0 24 24" aria-hidden="true">
          <path d="M12 3v3M5 6h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2z" />
          <circle cx="9" cy="12" r="1.4" />
          <circle cx="15" cy="12" r="1.4" />
          <path d="M9 16h6M2 10h2M20 10h2" />
        </svg>
        <el-input
          ref="editor"
          v-model="draft"
          type="textarea"
          aria-label="输入您的问题"
          :placeholder="busy ? 'AI 正在生成回答…' : '输入问题，Enter 发送，Shift+Enter 换行'"
          :disabled="busy"
          :autosize="{ minRows: 1, maxRows: 5 }"
          resize="none"
          @keydown.enter.exact="onEnter"
        />
        <button v-if="busy" class="stop" title="停止生成" @click="emit('stop')">停止</button>
        <button v-else title="发送" aria-label="发送" :disabled="!question" @click="submit">
          <svg width="17" height="17" viewBox="0 0 24 24" aria-hidden="true">
            <path d="M21 3 10.5 13.5M21 3l-6.5 18-4-8-8-4L21 3z" />
          </svg>
        </button>
      </div>
      <div class="prompts">
        <button
          v-for="(prompt, i) in examplePrompts.agent"
          :key="prompt"
          :disabled="busy"
          @click="fill([...mentions, prompt].join(' '))"
        >
          <b>0{{ i + 1 }}</b>{{ prompt }}
        </button>
      </div>
    </div>
    <div v-if="chatting" class="chat-head">
      对话中
      <button @click="emit('reset')">← 返回首页</button>
    </div>
    <WorkbenchFeatures v-else :allowed="allowed" :mentions="mentions" @reference="reference" />
  </section>
</template>

<style scoped lang="scss">
.workbench {
  --workbench-link: color-mix(in srgb, var(--lumina-primary) 80%, var(--lumina-text-primary));
  --workbench-soft: color-mix(in srgb, var(--lumina-primary-light) 12%, var(--lumina-bg-card));
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 38px 20px var(--lumina-spacing-2xl);
  font-size: var(--lumina-font-size-sm);
  line-height: 1.6;
  color: var(--lumina-text-secondary);
}
:global(.dark .workbench) {
  --workbench-link: color-mix(in srgb, var(--lumina-primary-light) 65%, var(--lumina-text-primary));
}
.welcome {
  text-align: center;
  margin-bottom: 20px;
  img {
    display: block;
    margin: 0 auto 11px;
    padding: 7px;
    border-radius: var(--lumina-radius-lg);
    background: var(--workbench-soft);
  }
  h1 {
    font-size: 19px;
    line-height: 1.6;
    font-weight: 700;
    margin-bottom: 7px;
  }
  p {
    font-size: 12.5px;
    line-height: 1.8;
  }
}
.ask {
  max-width: 900px;
  margin: auto;
}
button {
  display: inline-flex;
  align-items: center;
  gap: var(--lumina-spacing-xs);
  border: 0;
  background: transparent;
  color: var(--workbench-link);
  font: inherit;
  cursor: pointer;
}
button:disabled {
  cursor: default;
}
button:focus-visible {
  outline: 2px solid var(--workbench-link);
  outline-offset: 2px;
}
.mentions,
.prompts {
  display: flex;
  gap: var(--lumina-spacing-sm);
  flex-wrap: wrap;
  button {
    border-radius: var(--lumina-radius-full);
    font-size: 11.5px;
    padding: 5px 10px;
  }
}
.mentions {
  margin-bottom: var(--lumina-spacing-sm);
  button {
    background: var(--workbench-soft);
    border: 1px solid var(--lumina-border);
  }
}
.composer {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: var(--lumina-spacing-sm) var(--lumina-spacing-sm) var(--lumina-spacing-sm) var(--lumina-spacing-md);
  background: var(--lumina-bg-card);
  box-shadow: var(--lumina-shadow-sm);
  color: var(--workbench-link);
  border: 1px solid var(--lumina-border);
  border-radius: var(--lumina-radius-lg);
  &:focus-within {
    border-color: var(--lumina-primary-light);
    box-shadow: var(--lumina-shadow-glow);
  }
  svg {
    flex: none;
    fill: none;
    stroke: currentColor;
    stroke-width: 1.8;
    stroke-linejoin: round;
  }
  .el-textarea {
    flex: 1;
    min-width: 0;
  }
  :deep(.el-textarea__inner) {
    background: transparent;
    box-shadow: none;
    padding: 0;
    font-size: 12.5px;
    line-height: 22px;
    &::placeholder {
      color: var(--lumina-text-secondary);
    }
  }
  button {
    justify-content: center;
    flex: none;
    width: 36px;
    height: 36px;
    border-radius: 10px;
    color: var(--lumina-text-on-brand);
    background: var(--lumina-primary);
    &:disabled {
      background: var(--lumina-primary-light);
      opacity: var(--lumina-disabled-opacity);
    }
    &:enabled:hover {
      background: var(--lumina-primary-dark);
    }
    &.stop {
      background: var(--lumina-danger-dark);
    }
  }
}
.prompts {
  margin-top: 11px;
  justify-content: center;
  button {
    background: var(--lumina-bg-card);
    border: 1px solid var(--lumina-border);
    color: inherit;
    &:enabled:hover {
      border-color: var(--lumina-primary-light);
      color: var(--workbench-link);
    }
  }
  b {
    color: var(--workbench-link);
    font-size: 11px;
    font-weight: 600;
  }
}
.chatting {
  flex: none;
  max-height: 50%;
  padding-block: var(--lumina-spacing-lg) 0;
}
.chat-head {
  max-width: 720px;
  margin: var(--lumina-spacing-md) auto 0;
  display: flex;
  justify-content: space-between;
}
@media (max-width: 768px) {
  .workbench {
    padding: var(--lumina-spacing-lg) 12px;
  }
  .chatting {
    padding-block: var(--lumina-spacing-md) 0;
  }
  .chatting .prompts {
    flex-wrap: nowrap;
    justify-content: start;
    overflow-x: auto;
    scrollbar-width: none;
    button {
      flex: none;
    }
  }
}
</style>
