<script setup lang="ts">
import { ref, watch, onMounted, onBeforeUnmount } from 'vue'
import { searchStocks, stockPattern, type StockMatch } from '@/api/modules/pilot'
const props = defineProps<{ name: string }>()
const emit = defineEmits<{ navigate: [code: string] }>()
const root = ref<HTMLElement>()
const query = ref(props.name)
const matches = ref<StockMatch[]>()
const message = ref('')
let request: AbortController | undefined
let timer: number | undefined
function dismiss() {
  window.clearTimeout(timer)
  request?.abort()
  matches.value = undefined
}
function outside(event: PointerEvent) {
  if (!root.value?.contains(event.target as Node)) dismiss()
}
onMounted(() => document.addEventListener('pointerdown', outside))
onBeforeUnmount(() => {
  dismiss()
  document.removeEventListener('pointerdown', outside)
})
watch(
  query,
  (value) => {
    dismiss()
    const keyword = value.trim()
    if (!keyword) return
    const controller = (request = new AbortController())
    timer = window.setTimeout(async () => {
      try {
        const rows = await searchStocks(keyword, controller.signal)
        if (controller.signal.aborted) return
        matches.value = rows
        message.value = '未找到匹配股票'
      } catch {
        if (controller.signal.aborted) return
        message.value = '股票搜索失败，请稍后重试。'
        matches.value = []
      }
    }, 300)
  },
  { flush: 'sync' },
)
function choose(code = matches.value?.[0]?.code || query.value.trim().toUpperCase()) {
  if (!stockPattern.test(code)) return
  dismiss()
  emit('navigate', code)
}
</script>
<template>
  <div ref="root" class="stock-switcher" id="stockSwitcher">
    <input
      id="stockSearchInput"
      v-model="query"
      class="stock-search-input"
      autocomplete="off"
      maxlength="80"
      aria-label="搜索股票或代码"
      placeholder="搜索股票 / 代码"
      @focus="($event.target as HTMLInputElement).select()"
      @keydown.enter.prevent="!$event.isComposing && choose()"
      @keydown.esc="dismiss"
    />
    <div
      id="stockSearchDropdown"
      class="stock-search-dropdown"
      :style="{ display: matches ? 'block' : 'none' }"
    >
      <div v-if="matches && !matches.length" class="stock-search-empty" role="status">{{ message }}</div>
      <div
        v-for="item in matches"
        :key="item.code"
        class="stock-search-option"
        :data-code="item.code"
        tabindex="0"
        role="button"
        @click="choose(item.code)"
        @keydown.enter="choose(item.code)"
      >
        <span>{{ item.name || item.code }}</span
        ><span class="stock-search-option-code">{{ item.code }}</span>
      </div>
    </div>
  </div>
</template>
