<script setup lang="ts">
import { onBeforeUnmount, shallowRef, ref } from 'vue'
import { pilot, errorText, stockPattern } from '@/api/modules/pilot'
import StockDocument from './StockDocument.vue'
import type { StockSnapshot } from './interactions.js'
const props = defineProps<{ symbol: string }>()
const emit = defineEmits<{ navigate: [code: string] }>()
const snapshot = shallowRef<StockSnapshot>()
const error = ref('')
let current: AbortController
async function load() {
  current?.abort()
  const request = (current = new AbortController())
  error.value = ''
  snapshot.value = undefined
  try {
    const data = await pilot<StockSnapshot>(
      '/api/v1/reports/' + props.symbol + '?init=1',
      'GET',
      undefined,
      request.signal,
    )
    if (!data?.quote || data.symbol !== props.symbol) throw Error('报告数据不完整')
    if (!request.signal.aborted) snapshot.value = data
  } catch (e) {
    if (!request.signal.aborted) error.value = errorText(e)
  }
}
function navigate(code: string) {
  const symbol = code.toUpperCase()
  if (!stockPattern.test(symbol)) return
  if (symbol === props.symbol) void load()
  else emit('navigate', symbol)
}
onBeforeUnmount(() => current.abort())
void load()
</script>
<template>
  <div class="stock-viewport">
    <StockDocument v-if="snapshot" :snapshot="snapshot" @navigate="navigate" @refresh="load" />
    <div v-else role="status" class="center">
      {{ error || '正在生成个股分析报告…' }}<el-button v-if="error" @click="load">重试</el-button>
    </div>
  </div>
</template>
