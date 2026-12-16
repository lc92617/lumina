<script setup lang="ts">
import { computed, ref, reactive, watch, onUnmounted, nextTick, defineAsyncComponent } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Cpu, Plus, Clock, Sunny, Moon, Setting } from '@element-plus/icons-vue'
import { useAppStore } from '@/stores'
import { ACCESS_CHANGED, getWorkspaceAccess, type WorkspaceAccess } from '@/api/modules/wealth-advisor'
import { tabs, SCENE_GUIDES, type Tab, type Scene } from './scenes'
import { newThread, type Thread } from './useChat'
import ChatPanel from './ChatPanel.vue'
import HistoryDrawer from './HistoryDrawer.vue'
const Integrations = defineAsyncComponent(() => import('./Integrations.vue'))
const FearGreed = defineAsyncComponent(() => import('./FearGreed.vue'))
const Pilot = defineAsyncComponent(() => import('./Pilot.vue'))
const backToPlatform = `返回${import.meta.env.VITE_APP_TITLE}`
const route = useRoute(),
  router = useRouter(),
  app = useAppStore()
const access = ref<WorkspaceAccess | null>(),
  error = ref(false)
const allowed = computed(() =>
  tabs.filter((t) => access.value?.tabs.includes(t.key === 'stock-analysis' ? 'wealth-pilot' : t.key)),
)
const active = computed(
  () => allowed.value.find((t) => t.key === route.query.tab)?.key ?? allowed.value[0]?.key,
)
const scenes = computed(() =>
  allowed.value.map((t) => t.key).filter((key): key is Scene => key in SCENE_GUIDES),
)
const scene = computed(() => scenes.value.find((key) => key === active.value))
const sessions = reactive<Partial<Record<Scene, Thread>>>({})
const thread = computed(() => (scene.value ? sessions[scene.value] : undefined))
const historyOpen = ref(false),
  settings = ref(false),
  manage = ref(false)
const canManage = computed(() => access.value?.administrator && scenes.value.includes('agent'))
const nav = ref<HTMLElement>()
function select(tab: Tab) {
  void router.replace({ query: { ...route.query, tab } })
}
function restore(tab: Scene, value: Thread) {
  if (!scenes.value.includes(tab)) return
  sessions[tab] = value
  historyOpen.value = false
  select(tab)
}
watch(active, (key) => {
  if (!key) return
  if (scene.value) sessions[scene.value] ??= newThread()
  if (route.query.tab !== key) select(key)
  nextTick(() =>
    nav.value
      ?.querySelector('[aria-current="page"]')
      ?.scrollIntoView?.({ inline: 'center', block: 'nearest' }),
  )
})
let request: AbortController | undefined
async function refresh() {
  request?.abort()
  const controller = (request = new AbortController())
  error.value = false
  try {
    const result = await getWorkspaceAccess(controller.signal)
    if (controller.signal.aborted) return
    if (
      access.value &&
      (result?.tenantId !== access.value.tenantId || result?.userId !== access.value.userId)
    ) {
      for (const key of scenes.value) delete sessions[key]
    }
    access.value = result
    for (const key of Object.keys(sessions) as Scene[]) if (!scenes.value.includes(key)) delete sessions[key]
    if (scene.value) sessions[scene.value] ??= newThread()
    if (!canManage.value) manage.value = false
  } catch {
    if (!controller.signal.aborted) {
      for (const key of scenes.value) delete sessions[key]
      error.value = true
      access.value = null
    }
  }
}
function visible() {
  if (!document.hidden) void refresh()
}
function storage(e: StorageEvent) {
  if (!e.key || e.key === 'lumina_token') location.reload()
}
window.addEventListener(ACCESS_CHANGED, refresh)
window.addEventListener('storage', storage)
document.addEventListener('visibilitychange', visible)
onUnmounted(() => {
  request?.abort()
  window.removeEventListener(ACCESS_CHANGED, refresh)
  window.removeEventListener('storage', storage)
  document.removeEventListener('visibilitychange', visible)
})
void refresh()
</script>
<template>
  <div class="advisor">
    <div v-if="!access || !active" class="center" role="status">
      {{
        error
          ? '暂时无法读取工作台权限'
          : access === undefined
            ? '正在读取工作台权限…'
            : '当前账号没有财富工作台访问权限'
      }}
      <el-button v-if="error" @click="refresh">重试</el-button>
      <router-link to="/">{{ backToPlatform }}</router-link>
    </div>
    <template v-else>
      <header>
        <div class="bar">
          <router-link class="brand" to="/" :title="backToPlatform"
            ><el-icon :size="22"><Cpu /></el-icon>智能投顾<b>AI</b>助手</router-link
          >
          <nav ref="nav">
            <button
              v-for="t in allowed"
              :key="t.key"
              :aria-current="active === t.key ? 'page' : undefined"
              @click="select(t.key)"
            >
              {{ t.icon }} {{ t.label }}
            </button>
          </nav>
          <select
            class="mobile-tabs"
            aria-label="工作台功能"
            :value="active"
            @change="select(($event.target as HTMLSelectElement).value as Tab)"
          >
            <option v-for="t in allowed" :key="t.key" :value="t.key">{{ t.icon }} {{ t.label }}</option>
          </select>
          <div class="actions">
            <div v-if="active === 'stock-analysis'" id="stock-tools"></div>
            <button v-if="scene" title="新对话" @click="sessions[scene] = newThread()">
              <el-icon><Plus /></el-icon>
            </button>
            <button v-if="scenes.some((s) => s !== 'agent')" title="历史对话" @click="historyOpen = true">
              <el-icon><Clock /></el-icon>
            </button>
            <button title="切换主题" @click="app.toggleTheme()">
              <el-icon><Sunny v-if="app.theme === 'dark'" /><Moon v-else /></el-icon>
            </button>
            <button title="设置" @click="settings = true">
              <el-icon><Setting /></el-icon>
            </button>
            <router-link to="/" :title="backToPlatform"
              ><span>{{ access.username }}</span></router-link
            >
          </div>
        </div>
      </header>
      <ChatPanel v-if="scene && thread" :key="thread.key" :scene="scene" :thread="thread" />
      <FearGreed v-else-if="active === 'fear-greed'" :administrator="access.administrator" />
      <Pilot
        v-else
        :key="active"
        :analysis="active === 'stock-analysis'"
        :administrator="access.administrator"
      />
      <HistoryDrawer v-if="historyOpen" :scenes="scenes" @restore="restore" @close="historyOpen = false" />
      <el-drawer v-model="settings" title="设置" size="min(380px,100%)">
        <el-switch :model-value="app.theme === 'dark'" active-text="深色模式" @change="app.toggleTheme()" />
        <p>Enter 发送 · Shift + Enter 换行</p>
        <p>Esc 停止生成 · Ctrl + Enter 重新生成</p>
        <el-button
          v-if="canManage"
          @click="
            () => {
              manage = true
              settings = false
            }
          "
          >智能体集成管理</el-button
        >
      </el-drawer>
      <Integrations v-if="manage && canManage" @close="manage = false" />
    </template>
  </div>
</template>
<style scoped lang="scss">
.advisor {
  height: 100%;
  display: flex;
  flex-direction: column;
  color: var(--lumina-text-primary);
  font-size: 14px;
  --glass: color-mix(in srgb, var(--lumina-bg-card) 78%, transparent);
  --grid: color-mix(in srgb, var(--lumina-primary) 4%, transparent);
  background:
    radial-gradient(ellipse at 20% 50%, var(--lumina-bg-active), transparent 55%),
    linear-gradient(var(--grid) 1px, transparent 1px) 0 0/40px 40px,
    linear-gradient(90deg, var(--grid) 1px, transparent 1px) 0 0/40px 40px,
    var(--lumina-bg-page);
  :deep(.glass),
  header {
    background: var(--glass);
    backdrop-filter: blur(18px);
    box-shadow: var(--lumina-shadow-sm);
    border: 1px solid var(--lumina-border);
  }
  :deep(.glass) {
    border-radius: 16px;
    padding: 24px;
  }
  :deep(.center) {
    margin: auto;
    text-align: center;
    padding: 16px;
  }
  :deep(.scroll) {
    flex: 1;
    overflow: auto;
    min-height: 0;
    padding: 24px 16px;
  }
  :deep(.wide) {
    width: min(100%, 856px);
    margin: auto;
  }
}
.bar,
.actions,
.brand,
nav,
button {
  display: flex;
  align-items: center;
  white-space: nowrap;
}
.bar {
  max-width: 1280px;
  padding: 0 20px;
  margin: auto;
  gap: 16px;
  min-height: 64px;
}
.brand {
  font-size: 16px;
  font-weight: bold;
  color: inherit;
  text-decoration: none;
  border-bottom: 2px solid var(--lumina-primary);
  .el-icon,
  b {
    color: var(--lumina-primary);
  }
  .el-icon {
    margin-right: 10px;
  }
}
nav {
  margin-left: auto;
  overflow: auto;
  scrollbar-width: none;
  background: var(--lumina-bg-hover);
  padding: 4px;
  border-radius: 12px;
  scroll-behavior: smooth;
}
button {
  color: var(--lumina-text-secondary);
  border: none;
  border-radius: 8px;
  background: none;
  padding: 8px 12px;
  cursor: pointer;
  transition: background 0.2s;
}
button:hover {
  background: var(--lumina-bg-active);
  color: var(--lumina-primary);
}
button[aria-current] {
  background: var(--lumina-primary);
  color: var(--lumina-text-on-brand);
}
.actions button {
  padding: 8px;
  font-size: 18px;
}
.actions span {
  max-width: 100px;
  overflow: hidden;
  text-overflow: ellipsis;
  font-size: 12px;
}
.mobile-tabs {
  display: none;
}
.actions a {
  display: flex;
  color: inherit;
  text-decoration: none;
}
@media (max-width: 768px) {
  .bar {
    flex-wrap: wrap;
    justify-content: space-between;
    padding: 8px;
    gap: 4px;
  }
  nav {
    display: none;
  }
  .mobile-tabs {
    display: block;
    border: 1px solid var(--lumina-border);
    border-radius: 8px;
    padding: 6px;
    background: var(--lumina-bg-card);
    color: inherit;
    max-width: 140px;
    margin-left: auto;
  }
  .actions span {
    display: none;
  }
}
@media (max-width: 480px) {
  .mobile-tabs {
    order: 3;
    max-width: none;
    width: 100%;
  }
  .actions button {
    padding: 6px;
  }
}
@media (prefers-reduced-motion: reduce) {
  nav {
    scroll-behavior: auto;
  }
  button {
    transition: none;
  }
}
</style>
