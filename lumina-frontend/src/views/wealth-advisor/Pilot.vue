<script setup lang="ts">
import { computed, ref, watch, onUnmounted, defineAsyncComponent } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { stockPattern, searchStocks, errorText, type StockMatch } from '@/api/modules/pilot'
import { WEALTH_REACT_PATH } from '@/utils/app-redirect'
import Portfolio from './pilot/Portfolio.vue'
const Report = defineAsyncComponent(() => import('./pilot/Report.vue'))
const Services = defineAsyncComponent(() => import('./pilot/Services.vue'))
const Dialogue = defineAsyncComponent(() => import('./pilot/Dialogue.vue'))
const props = defineProps<{ analysis: boolean; administrator?: boolean }>()
const route = useRoute(),
  router = useRouter()
const pages = computed(() => [
  '客户持仓',
  '慧投 AI',
  '客户画像',
  '资金流水',
  '行业策略',
  '意见反馈',
  ...(props.administrator ? ['使用统计'] : []),
])
const section = ref('客户持仓')
watch(pages, (list) => {
  if (!list.includes(section.value)) section.value = list[0]
})
const key = computed(() => (props.analysis ? 'analysisSymbol' : 'pilotSymbol'))
const symbol = computed(() => {
  const value = String(route.query[key.value] || '').toUpperCase()
  return stockPattern.test(value) ? value : ''
})
const legacy = computed(() => WEALTH_REACT_PATH + route.fullPath.slice(route.path.length))
const query = ref(''),
  matches = ref<StockMatch[]>([]),
  error = ref(''),
  busy = ref(false)
let request: AbortController | undefined
function report(code?: string) {
  matches.value = []
  error.value = ''
  void router.push({ query: { ...route.query, [key.value]: code } })
}
function cancel() {
  request?.abort()
  matches.value = []
  busy.value = false
  error.value = ''
}
watch([query, symbol], cancel)
onUnmounted(cancel)
async function search() {
  const input = query.value.trim()
  if (!input || busy.value) return
  const upper = input.toUpperCase()
  if (stockPattern.test(upper)) return report(upper)
  const controller = (request = new AbortController())
  busy.value = true
  error.value = ''
  try {
    const list = await searchStocks(input, controller.signal)
    if (controller.signal.aborted) return
    const exact = list.filter((r) => r.code.split('.')[0] === upper || r.name === input)
    matches.value = exact.length ? exact : list
    if (matches.value.length === 1) report(matches.value[0].code)
    else if (!matches.value.length) error.value = '未找到匹配的股票，请检查代码或名称。'
  } catch (e) {
    if (!controller.signal.aborted) error.value = errorText(e)
  } finally {
    if (!controller.signal.aborted) busy.value = false
  }
}
</script>
<template>
  <main class="pilot scroll" :key="symbol">
    <div class="shell">
      <div class="toolbar">
        <el-button v-if="symbol" text @click="report()"
          >← {{ analysis ? '重新搜索' : '返回工作台' }}</el-button
        >
        <nav v-else-if="!analysis">
          <button
            v-for="item in pages"
            :key="item"
            :class="{ active: section === item }"
            @click="section = item"
          >
            {{ item }}
          </button>
        </nav>
        <a :href="legacy" target="_blank" rel="noopener">打开原版 ↗</a>
      </div>
      <section
        v-if="analysis || symbol || section === '客户持仓'"
        :class="{ 'search-card': analysis && !symbol }"
      >
        <template v-if="analysis && !symbol"
          ><h2>支持输入股票代码或名称进行分析</h2>
          <p>系统将从投顾结论、基本面、财务估值等 8 个维度生成分析报告</p></template
        >
        <form @submit.prevent="search">
          <el-input
            v-model="query"
            maxlength="80"
            clearable
            placeholder="搜索股票代码或名称，例如 600519 或 贵州茅台"
          /><el-button type="primary" native-type="submit" :loading="busy" :disabled="!query.trim()"
            >个股诊断</el-button
          >
        </form>
        <p v-if="error" role="alert">{{ error }}</p>
        <el-button v-for="item in matches" :key="item.code" text @click="report(item.code)"
          >{{ item.name }} · {{ item.code }}</el-button
        >
      </section>
      <Report v-if="symbol" :key="symbol" :symbol="symbol" :init="analysis" />
      <template v-else-if="!analysis">
        <Portfolio v-if="section === '客户持仓'" @report="report" />
        <Dialogue v-else-if="section === '慧投 AI'" />
        <Services v-else :key="section" :section="section" :administrator="administrator" />
      </template>
    </div>
  </main>
</template>
<style scoped lang="scss">
.pilot.scroll {
  padding: 16px;
  background: var(--lumina-bg-page);
}
.shell {
  max-width: 1300px;
  margin: auto;
  line-height: 1.65;
}
.toolbar,
nav,
form,
:deep(.row) {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.toolbar {
  margin-bottom: 14px;
}
nav {
  gap: 4px;
}
nav button {
  color: var(--lumina-text-secondary);
  border: 0;
  cursor: pointer;
  padding: 8px 14px;
  background: none;
  border-radius: 8px;
}
nav button:hover,
.active {
  color: var(--lumina-primary);
  background: var(--lumina-bg-card);
}
a {
  margin-left: auto;
  color: var(--lumina-primary);
  font-size: 13px;
}
form .el-input {
  flex: 1;
}
form {
  max-width: 640px;
}
.search-card {
  max-width: 680px;
  margin: 10vh auto;
  padding: 32px;
  background: var(--lumina-bg-card);
  border-radius: 16px;
  text-align: center;
}
:deep(.panel) {
  background: var(--lumina-bg-card);
  border: 1px solid var(--lumina-border);
  box-shadow: var(--lumina-shadow-sm);
  border-radius: 14px;
  padding: 20px;
  margin: 14px 0;
  min-width: 0;
  overflow-wrap: anywhere;
}
:deep(.grid) {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(200px, 100%), 1fr));
  gap: 14px;
}
:deep(.muted),
:deep(small) {
  color: var(--lumina-text-secondary);
  font-size: 13px;
}
:deep(h3) {
  font-size: 16px;
  margin: 0 0 12px;
}
:deep(p) {
  margin: 8px 0 14px;
}
:deep(.row .el-button) {
  margin: 0;
}
:deep(.up) {
  color: var(--lumina-danger);
}
:deep(.down) {
  color: var(--lumina-success-dark);
}
:deep(.line) {
  padding: 10px 0;
  border-bottom: 1px solid var(--lumina-border-light);
}
@media (max-width: 768px) {
  .pilot.scroll {
    padding: 10px;
  }
  :deep(.panel) {
    padding: 14px;
  }
  nav {
    flex-wrap: nowrap;
    overflow: auto;
    width: 100%;
    white-space: nowrap;
  }
}
</style>
