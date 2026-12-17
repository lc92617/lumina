<script setup lang="ts">
import { computed, ref, watch, onUnmounted } from 'vue'
import { Promotion, Search, MagicStick, User } from '@element-plus/icons-vue'
import { API_BASE, authorizedFetch } from '@/api/modules/wealth-advisor'
import { SCENE_GUIDES, examplePrompts, type Scene, type WorkspaceTab } from './scenes'
import { useChat, type Thread } from './useChat'
import MessageBubble from './MessageBubble.vue'
import RiskQuiz from './RiskQuiz.vue'
import Workbench from './Workbench.vue'
const props = defineProps<{ scene: Scene; thread: Thread; allowed: WorkspaceTab[] }>()
defineEmits<{ reset: [] }>()
const { busy, industry, horizon, customer, stages, send, retry, stop } = useChat(props.scene, props.thread)
const icons = {
  research: MagicStick,
  'fund-qa': Search,
  'wealth-advisor': User,
  'wealth-kb': Search,
}
const guide = computed(() =>
  props.scene === 'agent' ? null : { ...SCENE_GUIDES[props.scene], icon: icons[props.scene] },
)
const input = ref(''),
  quiz = ref(false),
  scroll = ref<HTMLElement>(),
  profile = ref('')
watch(
  customer,
  async (id, _, cleanup) => {
    if (props.scene !== 'wealth-advisor') return
    const controller = new AbortController()
    cleanup(() => controller.abort())
    profile.value = ''
    try {
      const res = await authorizedFetch(API_BASE + '/customers/' + encodeURIComponent(id), {
        signal: controller.signal,
      })
      if (!res.ok) return
      const data = await res.json()
      if (!controller.signal.aborted)
        profile.value = [data.name, data.age && data.age + '岁', data.risk_level, data.investment_horizon]
          .filter(Boolean)
          .join(' · ')
    } catch {
      if (!controller.signal.aborted) profile.value = '客户画像加载失败'
    }
  },
  { immediate: true },
)
function retryMessage(index: number) {
  if (index === props.thread.messages.length - 1) return retry()
  const previous = props.thread.messages[index - 1]
  if (previous?.role === 'user') void send(previous.content)
}
function scrollToEnd() {
  if (scroll.value) scroll.value.scrollTop = scroll.value.scrollHeight
}
function trackScroll() {
  const el = scroll.value
  if (el) follow = el.scrollHeight - el.scrollTop - el.clientHeight < 60
}
let follow = true
watch(
  () => [
    props.thread.messages.length,
    props.thread.messages.at(-1)?.content,
    stages.value.map((s) => s.status),
    busy.value,
    props.thread.messages.at(-1)?.tools?.map((t) => t.status),
  ],
  ([count], [previous]) => {
    if (guide.value || follow || count !== previous) scrollToEnd()
  },
  { flush: 'post' },
)
function submit() {
  if (!input.value.trim() || busy.value) return
  void send(input.value.trim())
  input.value = ''
}
function keyboard(e: KeyboardEvent) {
  if (e.isComposing || quiz.value || document.querySelector('.el-overlay:not([style*="display: none"])'))
    return
  if (e.key === 'Escape') stop()
  if (e.key === 'Enter' && e.ctrlKey) retry()
}
window.addEventListener('keydown', keyboard)
onUnmounted(() => window.removeEventListener('keydown', keyboard))
</script>
<template>
  <div v-if="!guide && thread.messages.length" class="chat-head">
    <button @click="$emit('reset')">← 返回首页</button>
    <b>慧投 AI 助手</b>
    <span role="status">{{ busy ? '生成中…' : '等待提问' }}</span>
    <button class="latest" @click="scrollToEnd">↓ 最新消息</button>
  </div>
  <main v-if="guide || thread.messages.length" ref="scroll" class="scroll" @scroll="trackScroll">
    <section v-if="guide && !thread.messages.length" class="welcome">
      <div class="glass">
        <el-icon class="badge" :size="28"><component :is="guide.icon" /></el-icon>
        <h2>{{ guide.title }}</h2>
        <p>{{ guide.desc }}</p>
        <div class="scopes">
          <div v-for="(items, i) in [guide.suits, guide.notSuits]" :key="i">
            <strong>{{ i ? '不适用场景' : '适用场景' }}</strong>
            <div v-for="item in items" :key="item">• {{ item }}</div>
          </div>
        </div>
      </div>
      <div v-if="scene === 'wealth-advisor'">
        <p>{{ profile }}</p>
        <el-button @click="quiz = true">风险评估问卷</el-button>
      </div>
      <p>快速开始</p>
      <div class="prompts">
        <button v-for="(prompt, i) in examplePrompts[scene]" :key="prompt" @click="send(prompt)">
          <b>0{{ i + 1 }}</b> {{ prompt }} ↗
        </button>
      </div>
    </section>
    <div v-else :class="scene === 'agent' ? 'conversation' : 'wide'">
      <MessageBubble
        v-for="(message, i) in thread.messages"
        :key="i"
        :message="message"
        :workbench="!guide"
        :busy="busy"
        :last="i === thread.messages.length - 1"
        @retry="retryMessage(i)"
      />
      <div v-if="busy && scene === 'research'" class="glass">
        <p v-for="stage in stages" :key="stage.key">{{ stage.name }} · {{ stage.status }}</p>
      </div>
    </div>
  </main>
  <Workbench
    v-if="scene === 'agent'"
    :allowed="allowed"
    :chatting="thread.messages.length > 0"
    :busy="busy"
    @send="send"
    @stop="stop"
  />
  <footer v-if="guide">
    <div class="wide">
      <div v-if="scene === 'research'" class="options">
        行业
        <select v-model="industry" :disabled="busy">
          <option
            v-for="v in ['综合', '新能源', '人工智能', '消费', '医药', '半导体', '金融科技', '高端制造']"
            :key="v"
          >
            {{ v }}
          </option>
        </select>
        期限
        <select v-model="horizon" :disabled="busy">
          <option v-for="v in ['短期', '中期', '长期']" :key="v">{{ v }}</option>
        </select>
      </div>
      <div v-if="scene === 'wealth-advisor'" class="options">
        客户
        <select v-model="customer" :disabled="busy">
          <option value="customer1">张三（平衡型）</option>
          <option value="customer2">李四（进取型）</option>
        </select>
      </div>
      <div class="glass compose">
        <el-input
          v-model="input"
          type="textarea"
          :autosize="{ minRows: 1, maxRows: 6 }"
          :disabled="busy"
          resize="none"
          :placeholder="busy ? 'AI 正在生成回答...' : '输入您的问题...（Enter 发送，Shift+Enter 换行）'"
          @keydown.enter.exact="
            (e: KeyboardEvent) => {
              if (!e.isComposing) {
                e.preventDefault()
                submit()
              }
            }
          "
        />
        <el-button v-if="busy" type="danger" @click="stop">停止</el-button>
        <el-button v-else type="primary" :icon="Promotion" :disabled="!input.trim()" @click="submit"
          >发送</el-button
        >
      </div>
      <small>AI 生成内容仅供参考，不构成投资建议</small>
    </div>
  </footer>
  <RiskQuiz v-if="quiz" @close="quiz = false" />
</template>
<style scoped lang="scss">
.chat-head {
  display: flex;
  align-items: center;
  gap: 12px;
  width: min(100% - 32px, 880px);
  margin-inline: auto;
  min-height: 54px;
  font-size: 13px;
  button {
    padding: 6px 10px;
    background: var(--lumina-bg-card);
  }
  b::before {
    content: '';
    display: inline-block;
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: var(--lumina-success);
    margin-right: 8px;
  }
  span {
    font-size: 11px;
    color: var(--lumina-text-secondary);
  }
  .latest {
    margin-left: auto;
  }
}
.conversation {
  max-width: 860px;
  margin: 0 auto;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 22px;
}
@media (max-width: 440px) {
  .chat-head {
    gap: 6px;
    span {
      display: none;
    }
    button {
      padding: 6px;
    }
  }
}

.welcome {
  max-width: 448px;
  margin: 48px auto 24px;
  text-align: center;
}
.badge {
  background: var(--lumina-primary-glow);
  color: var(--lumina-primary);
  border-radius: 16px;
  width: 56px;
  height: 56px;
}
h2 {
  font-size: 20px;
  margin-top: 16px;
}
p,
small,
.options {
  font-size: 12px;
  color: var(--lumina-text-secondary);
  margin: 16px 0 8px;
}
h2 + p {
  font-size: 14px;
  line-height: 1.6;
  margin: 6px 0 20px;
}
.scopes {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
  text-align: left;
  font-size: 12px;
  line-height: 1.8;
}
.scopes > div {
  padding: 12px;
  border-radius: 12px;
  color: color-mix(in srgb, var(--lumina-success) 65%, var(--lumina-text-primary));
  background: color-mix(in srgb, var(--lumina-success) 8%, transparent);
}
.scopes > div + div {
  color: color-mix(in srgb, var(--lumina-danger) 75%, var(--lumina-text-primary));
  background: color-mix(in srgb, var(--lumina-danger) 7%, transparent);
}
.prompts,
.compose,
.options {
  display: flex;
  align-items: center;
  gap: 8px;
}
.prompts {
  justify-content: center;
  flex-wrap: wrap;
}
button:not(.el-button),
select {
  background: var(--glass);
  padding: 8px 12px;
  border-radius: 8px;
  border: 1px solid var(--lumina-border);
  color: var(--lumina-text-secondary);
  font-size: 12px;
  cursor: pointer;
}
b,
button:not(.el-button):hover {
  color: var(--lumina-primary);
}
footer {
  padding: 0 16px 8px;
}
.compose.glass {
  padding: 12px 16px;
}
.compose:focus-within {
  border-color: var(--lumina-primary);
}
.compose :deep(textarea) {
  box-shadow: none;
  background: transparent;
}
small {
  display: block;
  text-align: center;
  margin-top: 8px;
}
@media (max-width: 768px) {
  .welcome {
    margin: 0 auto;
  }
  .welcome .glass {
    padding: 16px;
  }
  .scopes > div {
    padding: 8px;
  }
}
@media (prefers-reduced-motion: no-preference) {
  .welcome,
  .wide article {
    animation: enter 0.25s ease-out;
  }
}
@keyframes enter {
  from {
    opacity: 0;
    transform: translateY(6px);
  }
}
</style>
