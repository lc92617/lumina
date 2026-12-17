<script setup lang="ts">
import { computed, nextTick, shallowRef, useTemplateRef } from 'vue'
import type { InputInstance } from 'element-plus'
import { Close } from '@element-plus/icons-vue'
import { examplePrompts, trialTools, type WorkspaceTab } from './scenes'
import WorkbenchFeatures from './WorkbenchFeatures.vue'

const props = defineProps<{ allowed: WorkspaceTab[]; chatting: boolean; busy: boolean }>()
const emit = defineEmits<{ send: [message: string]; stop: [] }>()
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
      <div class="hero">
        <img src="./pilot/stock/huitou-ai.png" width="44" height="44" alt="" />
        <h1>慧投-智能投顾 AI 助手</h1>
      </div>
      <p>基于专业金融数据与投研资讯，为你提供个股、市场与产品分析支持</p>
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
      <div v-if="!chatting" class="prompts">
        <button
          v-for="prompt in examplePrompts.agent"
          :key="prompt"
          :disabled="busy"
          @click="fill([...mentions, prompt].join(' '))"
        >
          <b aria-hidden="true">✦</b>{{ prompt }}
        </button>
      </div>
    </div>
    <WorkbenchFeatures v-if="!chatting" :allowed="allowed" :mentions="mentions" @reference="reference" />
  </section>
</template>

<style scoped lang="scss">
.workbench {
  --workbench-link: color-mix(in srgb, var(--lumina-primary) 80%, var(--lumina-text-primary));
  --workbench-soft: color-mix(in srgb, var(--lumina-primary-light) 12%, var(--lumina-bg-card));
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 48px 20px var(--lumina-spacing-2xl);
  font-size: var(--lumina-font-size-sm);
  line-height: 1.6;
  color: var(--lumina-text-secondary);
}
:global(.dark .workbench) {
  --workbench-link: color-mix(in srgb, var(--lumina-primary-light) 65%, var(--lumina-text-primary));
}
.welcome {
  text-align: center;
  margin-bottom: 26px;
  .hero {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 12px;
  }
  img {
    display: block;
    box-shadow: var(--lumina-shadow-md);
    padding: 7px;
    border-radius: var(--lumina-radius-lg);
    background: var(--lumina-bg-card);
  }
  h1 {
    font-size: clamp(19px, 5vw, 25px);
    letter-spacing: -0.5px;
    line-height: 1.6;
    font-weight: 700;
    margin: 0;
  }
  p {
    font-size: 12.5px;
    line-height: 1.7;
    margin-top: 10px;
  }
}
.ask {
  max-width: 820px;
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
    padding: 6px 12px;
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
  align-items: flex-end;
  gap: 12px;
  > svg {
    margin-bottom: 11px;
    color: var(--lumina-primary-light);
  }
  padding: 9px 9px 9px 17px;
  background: var(--lumina-bg-card);
  box-shadow: var(--lumina-shadow-md);
  color: var(--workbench-link);
  border: 1px solid var(--lumina-border);
  border-radius: var(--lumina-radius-xl);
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
    padding: 8px 0;
    font-size: 13.5px;
    line-height: 24px;
    &::placeholder {
      color: var(--lumina-text-secondary);
    }
  }
  button {
    justify-content: center;
    flex: none;
    width: 40px;
    height: 40px;
    border-radius: 10px;
    color: var(--lumina-text-on-brand);
    background: var(--lumina-accent);
    box-shadow: var(--lumina-shadow-sm);
    &:disabled {
      cursor: not-allowed;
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
  margin-top: 14px;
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

@media (max-width: 768px) {
  .workbench {
    padding: 24px 12px;
  }
  .welcome p {
    font-size: 11.5px;
  }
}
.chatting {
  flex: none;
  width: min(100%, 912px);
  margin-inline: auto;
  padding: 12px 16px 16px;
  .ask {
    max-width: none;
  }
}
</style>
