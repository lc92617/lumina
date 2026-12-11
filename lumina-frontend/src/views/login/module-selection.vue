<script setup lang="ts">
import { computed, onUnmounted, shallowRef, watch } from 'vue'
import { ArrowRight, Grid, TrendCharts } from '@element-plus/icons-vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { listAccessibleModules } from '@/api/modules/user'
import { useUserStore } from '@/stores'
import type { PermissionModuleCode, R } from '@/types/api'
import { enterWealthAdvisor, WEALTH_ADVISOR_PATH } from '@/utils/app-redirect'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const userStore = useUserStore()

const modules = [
  {
    code: 'lumina',
    title: 'moduleSelection.lumina',
    description: 'moduleSelection.luminaDescription',
    icon: Grid
  },
  {
    code: 'ai-wealth-advisor-agent',
    title: 'moduleSelection.wealthAdvisor',
    description: 'moduleSelection.wealthAdvisorDescription',
    icon: TrendCharts
  }
] as const

const availableCodes = shallowRef<PermissionModuleCode[]>([])
const status = shallowRef<'loading' | 'ready' | 'error'>('loading')
const availableModules = computed(() => modules.filter(module => availableCodes.value.includes(module.code)))
let activeRequest: AbortController | undefined

function enterModule(code: PermissionModuleCode) {
  if (code === 'lumina') {
    return router.replace('/')
  }

  enterWealthAdvisor(route.query.redirect)
}

async function loadModules(token: string) {
  activeRequest?.abort()
  const controller = new AbortController()
  activeRequest = controller
  status.value = 'loading'
  availableCodes.value = []
  if (!token) return

  try {
    const { data } = await listAccessibleModules(controller.signal)
    const codes = new Set(data)
    if (codes.has('ai-wealth-advisor-agent')) {
      const response = await fetch(WEALTH_ADVISOR_PATH + 'api/access', {
        headers: { Authorization: `Bearer ${token}` },
        signal: controller.signal
      })
      if (response.status === 403 || response.status === 404) {
        codes.delete('ai-wealth-advisor-agent')
      } else {
        if (!response.ok) throw new Error('Could not check Wealth Advisor access')
        const access: R<{ tabs: string[] }> = await response.json()
        if (access.code !== 200 || !Array.isArray(access.data?.tabs)) {
          throw new Error('Invalid Wealth Advisor access response')
        }
        if (access.data.tabs.length === 0) codes.delete('ai-wealth-advisor-agent')
      }
    }

    if (controller.signal.aborted) return
    availableCodes.value = [...codes]
    const [first, second] = availableModules.value
    if (first && !second) {
      await enterModule(first.code)
      return
    }
    status.value = 'ready'
  } catch {
    if (!controller.signal.aborted) status.value = 'error'
  }
}

async function signOut() {
  activeRequest?.abort()
  try {
    await userStore.logout()
  } finally {
    await router.replace('/login')
  }
}

watch(() => userStore.token, loadModules, { immediate: true })
onUnmounted(() => activeRequest?.abort())
</script>

<template>
  <main class="module-selection" aria-labelledby="module-selection-title">
    <section class="selection-content">
      <header class="selection-header">
        <h1 id="module-selection-title">{{ t('moduleSelection.title') }}</h1>
        <el-button link @click="signOut">{{ t('moduleSelection.signOut') }}</el-button>
      </header>

      <p v-if="status === 'loading'" class="selection-status" role="status">
        {{ t('moduleSelection.loading') }}
      </p>
      <div v-else-if="status === 'error'" class="selection-status">
        <p role="alert">{{ t('moduleSelection.loadFailed') }}</p>
        <el-button @click="loadModules(userStore.token)">{{ t('moduleSelection.retry') }}</el-button>
      </div>
      <p v-else-if="availableModules.length === 0" class="selection-status" role="status">
        {{ t('moduleSelection.empty') }}
      </p>
      <div v-else class="module-grid">
        <button
          v-for="module in availableModules"
          :key="module.code"
          type="button"
          class="module-card"
          @click="enterModule(module.code)"
        >
          <el-icon class="module-icon" :size="24"><component :is="module.icon" /></el-icon>
          <span class="module-title">{{ t(module.title) }}</span>
          <span class="module-description">{{ t(module.description) }}</span>
          <el-icon class="module-arrow" :size="18"><ArrowRight /></el-icon>
        </button>
      </div>
    </section>
  </main>
</template>

<style scoped>
.module-selection {
  min-height: 100dvh;
  display: grid;
  place-items: center;
  padding: var(--lumina-spacing-lg);
  background: var(--lumina-bg-page);
  color: var(--lumina-text-primary);
}

.selection-content {
  width: min(100%, 760px);
}

.selection-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--lumina-spacing-md);
  margin-bottom: var(--lumina-spacing-lg);
}

.selection-header h1 {
  margin: 0;
  font-family: var(--lumina-font-display);
  font-size: var(--lumina-font-size-3xl);
}

.module-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--lumina-spacing-md);
}

.module-card {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--lumina-spacing-sm);
  padding: var(--lumina-spacing-lg);
  border: 1px solid var(--lumina-border);
  border-radius: var(--lumina-radius-lg);
  background: var(--lumina-bg-card);
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
  transition: border-color var(--lumina-transition-fast), box-shadow var(--lumina-transition-fast);
}

.module-card:hover,
.module-card:focus-visible {
  border-color: var(--lumina-primary);
}

.module-card:hover {
  box-shadow: var(--lumina-shadow-sm);
}

.module-card:focus-visible {
  outline: 2px solid var(--lumina-primary);
  outline-offset: 2px;
}

.module-icon {
  width: var(--lumina-spacing-2xl);
  height: var(--lumina-spacing-2xl);
  margin-bottom: var(--lumina-spacing-sm);
  border-radius: var(--lumina-radius-md);
  background: var(--lumina-bg-active);
  color: var(--lumina-primary);
}

.module-title {
  font-size: var(--lumina-font-size-xl);
  font-weight: var(--lumina-font-weight-semibold);
}

.module-description,
.selection-status,
.module-arrow {
  color: var(--lumina-text-secondary);
}

.module-arrow {
  position: absolute;
  top: var(--lumina-spacing-lg);
  right: var(--lumina-spacing-lg);
}

@media (max-width: 768px) {
  .module-grid {
    grid-template-columns: 1fr;
  }

  .selection-header h1 {
    font-size: var(--lumina-font-size-2xl);
  }
}
</style>
