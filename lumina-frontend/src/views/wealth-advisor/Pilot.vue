<script setup lang="ts">
import { computed, ref, watch, onUnmounted, defineAsyncComponent } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { stockPattern, searchStocks, errorText, type StockMatch } from '@/api/modules/pilot'
import { WEALTH_REACT_PATH } from '@/utils/app-redirect'
import Portfolio from './pilot/Portfolio.vue'
const Report = defineAsyncComponent(() => import('./pilot/Report.vue'))
const StockReport = defineAsyncComponent(() => import('./pilot/stock/StockReport.vue'))
const Services = defineAsyncComponent(() => import('./pilot/Services.vue'))
const Dialogue = defineAsyncComponent(() => import('./pilot/Dialogue.vue'))
const tools = document.getElementById('stock-tools')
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
  <template v-if="analysis">
    <Teleport :to="tools || 'body'" :disabled="!tools">
      <a class="original" :href="legacy" target="_blank" rel="noopener">打开原版 ↗</a>
    </Teleport>
    <StockReport v-if="symbol" :key="symbol" :symbol="symbol" @navigate="report" />
    <main v-else class="stock-search">
      <section aria-labelledby="stock-title">
        <h2 id="stock-title">支持输入股票代码或名称进行分析</h2>
        <p>系统将从投顾结论、基本面、财务估值等 8 个维度生成分析报告</p>
        <form @submit.prevent="search">
          <label>
            <svg
              width="20"
              height="20"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
              aria-hidden="true"
            >
              <circle cx="11" cy="11" r="8" />
              <path d="m21 21-4.35-4.35" />
            </svg>
            <input
              v-model="query"
              maxlength="80"
              aria-label="股票代码或名称"
              placeholder="例如 600519 或 贵州茅台"
            />
          </label>
          <button :disabled="busy || !query.trim()">
            {{ busy ? '正在查找…' : '开始分析' }}
          </button>
        </form>
        <p v-if="error" role="status">{{ error }}</p>
        <div v-if="matches.length" class="candidates">
          找到多个标的，请选择一只股票
          <ul>
            <li v-for="item in matches" :key="item.code">
              <button @click="report(item.code)">
                {{ item.name || item.code }}<span>{{ item.code }}</span>
              </button>
            </li>
          </ul>
        </div>
      </section>
    </main>
  </template>
  <main v-else class="pilot scroll" :key="symbol">
    <div class="shell">
      <div class="toolbar">
        <el-button v-if="symbol" text @click="report()">← 返回工作台</el-button>
        <nav v-else>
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
      <section v-if="symbol || section === '客户持仓'">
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
      <template v-else>
        <Portfolio v-if="section === '客户持仓'" @report="report" />
        <Dialogue v-else-if="section === '慧投 AI'" />
        <Services v-else :key="section" :section="section" :administrator="administrator" />
      </template>
    </div>
  </main>
</template>
<style scoped lang="scss">
.original {
  white-space: nowrap;
}
.stock-search {
  --bg: #fff;
  --ink: #1a1d2e;
  --sub: #5c6370;
  --hint: #9ca3af;
  --accent: #3b5bdb;
  --border: rgba(200, 210, 230, 0.5);
  display: flex;
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 64px 20px;
  color: var(--ink);
  font:
    16px/1.5 Inter,
    'Noto Sans SC',
    system-ui,
    -apple-system,
    sans-serif;
  section {
    width: min(100%, 672px);
    margin: auto;
  }
  h2 {
    font-size: 30px;
    line-height: 36px;
    text-align: center;
    font-weight: 700;
    margin: 0;
  }
  p {
    margin: 12px 0 0;
    text-align: center;
    color: var(--sub);
    line-height: 24px;
  }
  form {
    display: flex;
    max-width: none;
    margin-top: 32px;
    gap: 12px;
    flex-wrap: nowrap;
  }
  label {
    position: relative;
    flex: 1;
    min-width: 0;
  }
  svg {
    position: absolute;
    left: 16px;
    top: 14px;
    color: var(--hint);
  }
  input,
  button {
    height: 48px;
    font: inherit;
    border-radius: 12px;
  }
  input {
    width: 100%;
    border: 1px solid var(--border);
    background: var(--bg);
    color: inherit;
    padding: 0 16px 0 48px;
  }
  input::placeholder {
    color: var(--hint);
  }
  input:focus-visible {
    outline: 2px solid var(--accent);
  }
  button {
    border: 0;
    padding: 0 24px;
    color: white;
    background: var(--accent);
    cursor: pointer;
    font-weight: 500;
  }
  button:disabled {
    opacity: 0.5;
    cursor: not-allowed;
  }
  button:hover {
    background: #364fc7;
  }
  .candidates {
    margin-top: 16px;
    border: 1px solid var(--border);
    border-radius: 12px;
    background: var(--bg);
    color: var(--sub);
    font-size: 14px;
    padding: 12px 16px;
  }
  ul {
    max-height: 224px;
    overflow: auto;
    list-style: none;
    margin: 4px 0 0;
    padding: 0;
  }
  li + li {
    border-top: 1px solid var(--border);
  }
  li button {
    width: 100%;
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 0 8px;
    background: transparent;
    color: var(--ink);
    height: 40px;
    border-radius: 6px;
  }
  li button:hover {
    background: color-mix(in srgb, var(--accent) 10%, transparent);
  }
  span {
    font-variant-numeric: tabular-nums;
    color: var(--sub);
  }
  @media (max-width: 639px) {
    padding: 40px 20px;
    form {
      flex-direction: column;
      align-items: stretch;
    }
    h2 {
      font-size: 24px;
      line-height: 32px;
    }
    p {
      font-size: 14px;
    }
  }
}
:global(.dark .stock-search) {
  --bg: #1a2332;
  --ink: #e8ecf1;
  --sub: #8fa0b5;
  --hint: #556677;
  --accent: #5b8af7;
  --border: rgba(255, 255, 255, 0.08);
}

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
