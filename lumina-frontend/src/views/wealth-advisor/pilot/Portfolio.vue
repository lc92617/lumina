<script setup lang="ts">
import { computed, ref, onUnmounted } from 'vue'
import { ElMessageBox, ElMessage } from 'element-plus'
import {
  pilot,
  numberText as fmt,
  percent,
  errorText,
  type Workspace,
  type Holding,
} from '@/api/modules/pilot'
import PositionEditor from './PositionEditor.vue'
import Shadow from './Shadow.vue'
defineEmits<{ report: [string] }>()
const data = ref<Workspace>(),
  error = ref(''),
  loading = ref(false)
const profile = computed(() => data.value?.customer_profile)
const editing = ref<Holding | null>(),
  shadow = ref<Holding>()
const question = ref(''),
  diagnosing = ref(false)
interface Diagnosis {
  headline: string
  source: string
  risk_level: string
  style_view: string
  suitability_view: string
  behavior_view: string
  pnl_view: string
  market_view: string
  risks: string[]
  actions: string[]
  talking_points: string[]
  follow_ups: string[]
}
const diagnosis = ref<Diagnosis>()
const scope = new AbortController()
onUnmounted(() => scope.abort())
async function refresh() {
  editing.value = undefined
  shadow.value = undefined
  diagnosis.value = undefined
  loading.value = true
  error.value = ''
  try {
    data.value = await pilot<Workspace>('/api/v1/workspace', 'GET', undefined, scope.signal)
  } catch (e) {
    error.value = errorText(e)
  } finally {
    loading.value = false
  }
}
async function remove(row: Holding) {
  if (
    !(await ElMessageBox.confirm('确定移除 ' + row.name + '（' + row.symbol + '）的持仓？').catch(
      () => false,
    ))
  )
    return
  try {
    await pilot('/api/v1/holdings/' + row.id, 'DELETE')
    await refresh()
  } catch (e) {
    ElMessage.error(errorText(e))
  }
}
async function diagnose(deep: boolean) {
  diagnosing.value = true
  try {
    const result = await pilot<{ diagnosis: Diagnosis }>(
      '/portfolio/diagnosis' + (deep ? '' : '/quick'),
      'POST',
      { question: question.value },
      scope.signal,
    )
    diagnosis.value = result.diagnosis
  } catch (e) {
    if (!scope.signal.aborted) ElMessage.error(errorText(e))
  } finally {
    diagnosing.value = false
  }
}
void refresh()
</script>
<template>
  <div v-loading="loading" class="portfolio">
    <el-alert v-if="error" type="error" :closable="false"
      >{{ error }} <el-button link @click="refresh">重试</el-button></el-alert
    >
    <template v-if="data && profile">
      <section class="panel customer">
        <div class="row">
          <strong>{{ profile.name }}</strong
          ><el-tag>{{ profile.suitability_rating }}</el-tag
          ><span>{{ profile.age }} 岁 · {{ profile.region }}</span
          ><span>风险偏好 {{ profile.risk_preference }}</span
          ><span>投资风格 {{ profile.invest_style }}</span
          ><span>平均持仓 {{ profile.average_holding_days }} 天</span
          ><span>盈利标的 {{ percent(profile.profitable_rate) }}</span>
        </div>
      </section>
      <div class="grid stats">
        <div class="panel">
          <small>账户总资产（元）</small><strong>{{ fmt(data.total_asset) }}</strong>
        </div>
        <div class="panel">
          <small>可用资金（元）</small><strong>{{ fmt(data.cash_balance) }}</strong>
        </div>
        <div class="panel">
          <small>权益仓位</small><strong>{{ percent(data.position_ratio) }}</strong>
        </div>
        <div class="panel">
          <small>持仓盈亏（元）</small
          ><strong :class="data.total_pnl > 0 ? 'up' : data.total_pnl < 0 ? 'down' : ''">{{
            fmt(data.total_pnl)
          }}</strong>
        </div>
      </div>
      <el-alert
        v-if="data.holdings.some((h) => h.quote.price == null)"
        type="warning"
        :closable="false"
        title="部分标的缺少行情，未计入持仓市值及盈亏。"
      />
      <section class="panel">
        <h3>客户持仓诊断</h3>
        <div class="row">
          <el-input
            v-model="question"
            maxlength="500"
            placeholder="输入关注的问题，例如持仓集中度如何？"
            style="flex: 1; min-width: 200px"
          />
          <el-button :loading="diagnosing" :disabled="!data.holdings.length" @click="diagnose(false)"
            >快速诊断</el-button
          >
          <el-button
            type="primary"
            :loading="diagnosing"
            :disabled="!data.holdings.length"
            @click="diagnose(true)"
            >AI 深度诊断</el-button
          >
        </div>
        <template v-if="diagnosis">
          <p>
            <el-tag>{{ diagnosis.risk_level }}</el-tag> {{ diagnosis.headline }}
          </p>
          <div class="grid">
            <div
              v-for="(value, key) in {
                客户风格: diagnosis.style_view,
                适当性: diagnosis.suitability_view,
                交易行为: diagnosis.behavior_view,
                盈亏分析: diagnosis.pnl_view,
                市场匹配: diagnosis.market_view,
              }"
              :key="key"
            >
              <b>{{ key }}</b>
              <p>{{ value }}</p>
            </div>
          </div>
          <div class="grid">
            <div
              v-for="(items, label) in {
                风险提示: diagnosis.risks,
                组合优化建议: diagnosis.actions,
                沟通要点: diagnosis.talking_points,
                下次沟通前需核实: diagnosis.follow_ups,
              }"
              :key="label"
            >
              <b>{{ label }}</b>
              <p v-for="item in items" :key="item">· {{ item }}</p>
            </div>
          </div>
          <small>{{ diagnosis.source }}</small></template
        >
      </section>
      <section class="panel">
        <div class="row">
          <h3 style="margin: 0 auto 0 0">持仓明细 · {{ data.holdings.length }}</h3>
          <el-button :disabled="diagnosing" @click="refresh">刷新</el-button
          ><el-button type="primary" :disabled="diagnosing" @click="editing = null">＋ 新增持仓</el-button>
        </div>
        <el-table :data="data.holdings" empty-text="暂无持仓，点击新增持仓开始" style="margin-top: 16px">
          <el-table-column label="标的" fixed width="145"
            ><template #default="{ row }"
              ><el-button link type="primary" @click="$emit('report', row.symbol)">{{
                row.name || row.symbol
              }}</el-button
              ><br /><small>{{ row.symbol }} {{ row.industry }}</small></template
            ></el-table-column
          >
          <el-table-column label="最新价 / 涨跌" width="130"
            ><template #default="{ row }"
              >{{ fmt(row.quote.price) }} <small v-if="row.quote.is_previous_close">前收</small><br /><span
                :class="row.quote.change_pct > 0 ? 'up' : 'down'"
                >{{ percent(row.quote.change_pct) }}</span
              ></template
            ></el-table-column
          >
          <el-table-column label="数量 / 成本" width="116"
            ><template #default="{ row }"
              >{{ row.quantity }} / {{ fmt(row.cost_price) }}</template
            ></el-table-column
          >
          <el-table-column label="市值 / 占比" width="140" sortable prop="market_value"
            ><template #default="{ row }"
              >{{ fmt(row.market_value) }}<br />{{ percent(row.weight) }}</template
            ></el-table-column
          >
          <el-table-column label="盈亏率" prop="pnl_pct" sortable width="110"
            ><template #default="{ row }"
              ><span :class="row.pnl_pct > 0 ? 'up' : 'down'">{{ percent(row.pnl_pct) }}</span></template
            ></el-table-column
          >
          <el-table-column label="买入日期 / 标签" min-width="135"
            ><template #default="{ row }"
              >{{ row.buy_date || '—' }}<br />{{ row.tags }}</template
            ></el-table-column
          >
          <el-table-column label="诊断" min-width="120"
            ><template #default="{ row }"
              >{{ row.score || '—' }} {{ row.suggestion }}</template
            ></el-table-column
          >
          <el-table-column label="操作" width="212"
            ><template #default="{ row }"
              ><el-button link type="primary" @click="$emit('report', row.symbol)">报告</el-button
              ><el-button link :disabled="diagnosing" @click="editing = row">调整</el-button
              ><el-button link :disabled="diagnosing" @click="shadow = row">{{
                row.shadow.active ? '影子收益' : '影子计划'
              }}</el-button
              ><el-button link type="danger" :disabled="diagnosing" @click="remove(row)"
                >移除</el-button
              ></template
            ></el-table-column
          >
        </el-table>
      </section>
      <PositionEditor
        v-if="editing !== undefined"
        :holding="editing"
        :holdings="data.holdings"
        @close="editing = undefined"
        @saved="refresh"
      />
      <Shadow v-if="shadow" :holding="shadow" @close="shadow = undefined" @saved="refresh" />
    </template>
  </div>
</template>
<style scoped>
.portfolio {
  min-height: 160px;
  margin-top: 14px;
}
.customer strong {
  font-size: 20px;
}
.customer .row {
  gap: 20px;
}
.stats .panel {
  margin: 0;
  font-variant-numeric: tabular-nums;
}
.stats strong {
  display: block;
  font-size: clamp(18px, 2vw, 26px);
}
.stats .panel:first-child {
  background: var(--lumina-primary);
  color: var(--lumina-text-on-brand);
}
.stats .panel:first-child small {
  color: inherit;
}
@media (max-width: 768px) {
  .stats.grid {
    grid-template-columns: 1fr 1fr;
    gap: 8px;
  }
  .stats strong {
    font-size: 16px;
  }
  .customer .row {
    gap: 8px;
  }
}
</style>
