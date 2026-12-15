<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import {
  getFearGreedByDate,
  getLatestFearGreed,
  pushFearGreedToWework,
  uploadFearGreedExcel,
  type FearGreedRecord,
} from '@/api/modules/wealth-advisor'

/** 今日日期（YYYY-MM-DD，本地时区） */
function todayStr(): string {
  const d = new Date()
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`
}

/** 5 因子展示配置 */
const FACTORS: { key: keyof FearGreedRecord; label: string; desc: string }[] = [
  { key: 'score_volume', label: '成交量', desc: '成交额相对 20 日均值' },
  { key: 'score_erp', label: 'ERP', desc: '股债性价比' },
  { key: 'score_strength', label: '股价强度', desc: '指数相对高点位置' },
  { key: 'score_safehaven', label: '避险需求', desc: '避险资产相对强度' },
  { key: 'score_margin', label: '融资买入占比', desc: '杠杆资金活跃度' },
]

/** 原始指标展示配置 */
const RAW_METRICS: { key: keyof FearGreedRecord; label: string; unit?: string }[] = [
  { key: 'close', label: '收盘点位' },
  { key: 'amount_yi', label: '成交额', unit: '亿' },
  { key: 'amount_ma20_yi', label: '成交额20日均值', unit: '亿' },
  { key: 'erp', label: 'ERP', unit: '%' },
  { key: 'high_pct', label: '距高点', unit: '%' },
  { key: 'safehaven_pct', label: '避险强度', unit: '%' },
  { key: 'margin_ratio_pct', label: '融资买入占比', unit: '%' },
]

function fmt(v: unknown, digits = 2): string {
  if (v == null || v === '') return '--'
  const n = Number(v)
  return Number.isFinite(n) ? n.toFixed(digits) : String(v)
}

defineProps<{ administrator: boolean }>()
const date = ref(todayStr()),
  record = ref<FearGreedRecord>(),
  error = ref(''),
  busy = ref(false)
const file = ref<HTMLInputElement>(),
  target = ref(''),
  kind = ref('touser')
async function run(action: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await action()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '操作失败'
  } finally {
    busy.value = false
  }
}
async function load(day: string) {
  record.value = undefined
  date.value = day
  record.value = await getFearGreedByDate(day, true)
}
onMounted(() =>
  run(async () => {
    const day = new URLSearchParams(location.search).get('date')
    if (day && /^\d{4}-\d{2}-\d{2}$/.test(day)) return load(day)
    const latest = await getLatestFearGreed().catch(() => null)
    await load(latest?.trade_date || todayStr())
  }),
)
function upload() {
  const selected = file.value?.files?.[0]
  if (!selected || !file.value) return
  file.value.value = ''
  void run(async () => {
    const result = await uploadFearGreedExcel(selected)
    ElMessage.success('已生成 ' + result.trade_date + ' 恐贪指数')
    await load(result.trade_date)
  })
}
function csv() {
  if (!record.value?.csv_content) return
  const a = document.createElement('a')
  a.href = URL.createObjectURL(
    new Blob(['\ufeff', record.value.csv_content], { type: 'text/csv;charset=utf-8' }),
  )
  a.download = 'fear_greed_index_b_' + record.value.trade_date + '.csv'
  a.click()
  URL.revokeObjectURL(a.href)
}
function openReport() {
  const url = new URL(location.href)
  url.searchParams.set('date', record.value!.trade_date)
  window.open(url, '_blank', 'noopener')
}
function push() {
  void run(async () => {
    const result = await pushFearGreedToWework({
      trade_date: record.value?.trade_date,
      ...(target.value.trim() ? { [kind.value]: target.value.trim() } : {}),
    })
    ElMessage.success('已推送 ' + result.trade_date)
  })
}
</script>
<template>
  <main class="scroll">
    <div v-loading="busy" class="report">
      <section class="glass tools">
        <h3>恐惧贪婪指数</h3>
        <input v-model="date" type="date" aria-label="交易日" />
        <el-button type="primary" :disabled="!date" @click="run(() => load(date))">查询</el-button>
        <template v-if="administrator"
          ><input ref="file" hidden type="file" accept=".xls,.xlsx" @change="upload" /><el-button
            @click="file?.click()"
            >上传 Excel 生成</el-button
          ></template
        >
        <el-button @click="run(() => load(record?.trade_date || date))">刷新</el-button>
        <el-button :disabled="!record?.csv_content" @click="csv">CSV</el-button>
        <el-button :disabled="!record?.html_content" @click="openReport">新窗口</el-button>
        <template v-if="administrator">
          <select v-model="kind">
            <option value="touser">成员</option>
            <option value="totag">标签</option>
          </select>
          <el-input v-model="target" style="width: 190px" placeholder="多个 ID 用 | 分隔，留空默认" />
          <el-button :disabled="!record" @click="push">推送企微</el-button>
        </template>
      </section>
      <el-alert v-if="error" :title="error" type="error" :closable="false" />
      <template v-if="record">
        <section class="glass summary">
          <div>
            {{ record.trade_date }}
            <h1>{{ fmt(record.fgi, 1) }} {{ record.emoji }}</h1>
            {{ record.label }}
          </div>
          <div v-for="f in FACTORS" :key="f.key" :title="f.desc">
            {{ f.label }}
            <h3>{{ fmt(record[f.key], 1) }}</h3>
            <el-progress
              :percentage="Math.min(100, Math.max(0, Number(record[f.key]) || 0))"
              :show-text="false"
            />
          </div>
        </section>
        <section class="glass tools">
          <span v-for="m in RAW_METRICS" :key="m.key"
            >{{ m.label }} <b>{{ fmt(record[m.key]) }}{{ m.unit }}</b></span
          >
        </section>
        <section v-if="record.html_content" class="glass">
          <h3>当日报告</h3>
          <iframe sandbox="allow-scripts" title="恐惧贪婪指数报告" :srcdoc="record.html_content" />
        </section>
        <el-empty v-else description="该记录未保存 HTML 快照" />
      </template>
    </div>
  </main>
</template>
<style scoped>
.report {
  max-width: 1240px;
  margin: auto;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 16px;
}
.tools,
.summary {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-items: center;
  font-size: 13px;
}
.tools .el-button {
  margin: 0;
}
.summary > div {
  flex: 1;
  min-width: 120px;
}
h1,
b {
  color: var(--lumina-primary);
}
h3 {
  margin: 8px 0;
}
iframe {
  width: 100%;
  height: 80vh;
  border: 0;
}
input,
select {
  background: var(--lumina-bg-input);
  color: inherit;
  border: 1px solid var(--lumina-border);
  padding: 6px;
  border-radius: 6px;
}
</style>
