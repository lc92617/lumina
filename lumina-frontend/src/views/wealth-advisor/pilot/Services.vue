<script setup lang="ts">
import { ref, reactive, onUnmounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { pilot, errorText, form, numberText as fmt, type Workspace, type Customer } from '@/api/modules/pilot'
import Chart from './Chart.vue'
const props = defineProps<{ section: string; administrator?: boolean }>()
const busy = ref(false),
  error = ref(''),
  comment = ref('')
const scope = new AbortController()
onUnmounted(() => scope.abort())
const customer = ref<Customer>(),
  profile = ref<{
    summary?: string
    tags?: string[]
    analysis?: string
    suggestions?: string[]
    radar_scores?: Record<string, number>
  }>()
const strategy = ref<{
  strategy: { main_view: string; drivers: string; summary: string }
  industry_details: { n: string; r: string; qt: string }[]
}>()
const fund = ref<{
  cash_balance: number
  transactions: {
    created_at: string
    tx_type: string
    symbol: string
    quantity: number
    amount: number
    price: number
  }[]
}>()
const feedback = ref<{
  feedbacks: { id: number; content: string; created_at: string }[]
  ai_summary?: { overview: string; directions: string[] }
}>()
const usage = ref<{
  active_users: number
  reports: number
  total: number
  actions: Record<string, string>
  accounts: string[]
  rows: { account: string; action: string; result: string; occurred_at: string; symbol: string }[]
  action_counts: Record<string, number>
  stocks: [string, string, number][]
}>()
const filter = reactive({ account: '', action: '', symbol: '', start: '', end: '' }),
  page = ref(1)
const scores = {
  risk_tolerance: '风险承受',
  diversification: '分散度',
  value_vs_growth: '价值成长',
  industry_focus: '行业集中',
  health_score: '健康度',
}
async function load(action?: string, body?: unknown) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  const signal = scope.signal
  try {
    if (action) {
      await pilot(action, 'POST', body, signal)
      comment.value = ''
      ElMessage.success('操作成功')
    }
    switch (props.section) {
      case '客户画像':
        customer.value = (
          await pilot<Workspace>('/api/v1/workspace', 'GET', undefined, signal)
        ).customer_profile
        profile.value = (
          await pilot<{ profile: typeof profile.value }>('/profile', 'GET', undefined, signal)
        ).profile
        break
      case '资金流水':
        fund.value = await pilot('/fund', 'GET', undefined, signal)
        break
      case '行业策略':
        strategy.value = await pilot('/strategy', 'GET', undefined, signal)
        break
      case '意见反馈':
        feedback.value = await pilot('/feedback', 'GET', undefined, signal)
        break
      case '使用统计': {
        if (!props.administrator) return
        const query = new URLSearchParams({ tab: 'users', page: String(page.value) })
        for (const [key, value] of Object.entries(filter)) if (value) query.set(key, value)
        usage.value = await pilot('/admin/usage?' + query, 'GET', undefined, signal)
      }
    }
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
async function confirmAction(path: string, description: string) {
  if (await ElMessageBox.confirm(description, '确认操作', { type: 'warning' }).catch(() => false))
    await load(path)
}
function update() {
  if (!customer.value) return
  const { name, ...rest } = customer.value
  void load('/portfolio/customer-profile', { ...rest, customer_name: name })
}
void load()
</script>
<template>
  <section v-loading="busy" class="panel" style="min-height: 180px">
    <h3>{{ section }}</h3>
    <el-alert v-if="error" type="error" :closable="false"
      >{{ error }} <el-button link @click="load()">重试</el-button></el-alert
    >
    <template v-if="customer">
      <el-form label-position="top" class="grid">
        <el-form-item label="姓名"><el-input v-model="customer.name" maxlength="30" /></el-form-item>
        <el-form-item label="年龄"
          ><el-input-number v-model="customer.age" :min="18" :max="100"
        /></el-form-item>
        <el-form-item label="地域"><el-input v-model="customer.region" maxlength="40" /></el-form-item>
        <el-form-item label="风险偏好"
          ><el-input v-model="customer.risk_preference" maxlength="20"
        /></el-form-item>
        <el-form-item label="适当性评级"
          ><el-select v-model="customer.suitability_rating"
            ><el-option v-for="n in 5" :key="n" :value="'C' + n" /></el-select
        ></el-form-item>
        <el-form-item label="投资风格"
          ><el-input v-model="customer.invest_style" maxlength="20"
        /></el-form-item>
        <el-form-item label="平均持仓天数（优先按持仓计算）"
          ><el-input-number v-model="customer.average_holding_days" :min="1" :max="3650"
        /></el-form-item>
      </el-form>
      <el-button type="primary" @click="update">保存画像</el-button
      ><el-button @click="load('/profile/generate')">基于已保存数据生成画像</el-button>
      <template v-if="profile?.summary">
        <p>{{ profile.summary }}</p>
        <el-tag v-for="tag in profile.tags" :key="tag">{{ tag }}</el-tag>
        <Chart
          v-if="profile.radar_scores"
          radar
          :labels="Object.values(scores)"
          :series="[{ name: '客户画像', data: [Object.keys(scores).map((k) => profile?.radar_scores?.[k])] }]"
        />
        <p>{{ profile.analysis }}</p>
        <p v-for="s in profile.suggestions" :key="s">{{ s }}</p>
      </template></template
    >
    <template v-if="fund">
      <h2>可用资金 ¥ {{ fmt(fund.cash_balance) }}</h2>
      <div class="row">
        <el-button @click="confirmAction('/fund/mock_trades', '确认生成模拟交易流水？')">模拟流水</el-button>
        <el-button
          @click="confirmAction('/fund/mock_million_portfolio', '将重建当前模拟持仓和资金，确定继续？')"
          >百万模拟建仓</el-button
        >
        <el-button
          type="danger"
          plain
          @click="confirmAction('/fund/clear_portfolio', '将清空持仓并重置模拟资金，确定继续？')"
          >清空模拟持仓</el-button
        >
      </div>
      <el-table :data="fund.transactions"
        ><el-table-column prop="created_at" label="时间" min-width="200" /><el-table-column
          prop="tx_type"
          label="类型"
        /><el-table-column prop="symbol" label="标的" /><el-table-column
          prop="quantity"
          label="数量"
        /><el-table-column prop="price" label="价格" /><el-table-column label="金额"
          ><template #default="{ row }">{{ fmt(row.amount) }}</template></el-table-column
        ></el-table
      >
    </template>
    <template v-if="strategy">
      <el-form label-position="top" :disabled="!administrator">
        <el-form-item label="核心主线"
          ><el-input v-model="strategy.strategy.main_view" type="textarea"
        /></el-form-item>
        <el-form-item label="驱动因素（每行一项）"
          ><el-input v-model="strategy.strategy.drivers" type="textarea" :rows="4"
        /></el-form-item>
        <el-form-item label="行业总结"
          ><el-input v-model="strategy.strategy.summary" type="textarea"
        /></el-form-item>
      </el-form>
      <template v-if="administrator"
        ><el-button type="primary" @click="load('/strategy/update', form(strategy.strategy))"
          >保存策略</el-button
        ><el-button @click="confirmAction('/strategy/sync', '同步并覆盖当前行业策略？')"
          >同步行业策略</el-button
        ></template
      >
      <el-table :data="strategy.industry_details"
        ><el-table-column prop="n" label="行业" /><el-table-column prop="r" label="评级" /><el-table-column
          prop="qt"
          label="趋势"
      /></el-table>
    </template>
    <template v-if="feedback">
      <el-input v-model="comment" type="textarea" placeholder="输入建议" :rows="3" />
      <el-button
        type="primary"
        :disabled="!comment.trim()"
        @click="load('/feedback/submit', form({ content: comment.trim() }))"
        >提交反馈</el-button
      >
      <el-button v-if="administrator" @click="load('/feedback/summarize')">AI 总结</el-button>
      <p>{{ feedback.ai_summary?.overview }}</p>
      <p v-for="item in feedback.ai_summary?.directions" :key="item">{{ item }}</p>
      <div v-for="row in feedback.feedbacks" :key="row.id" class="line">
        <small>{{ row.created_at }}</small>
        <p>{{ row.content }}</p>
      </div>
    </template>
    <template v-if="usage">
      <div class="row">
        <el-select v-model="filter.account" clearable placeholder="所有账户" style="width: 160px"
          ><el-option v-for="a in usage.accounts" :key="a" :value="a"
        /></el-select>
        <el-select v-model="filter.action" clearable placeholder="所有操作" style="width: 160px"
          ><el-option v-for="(label, k) in usage.actions" :key="k" :label="label" :value="k"
        /></el-select>
        <el-input v-model="filter.symbol" placeholder="标的代码" style="width: 140px" />
        <el-date-picker
          v-model="filter.start"
          value-format="YYYY-MM-DD"
          placeholder="开始日期"
        /><el-date-picker v-model="filter.end" value-format="YYYY-MM-DD" placeholder="结束日期" />
        <el-button
          @click="
            () => {
              page = 1
              load()
            }
          "
          >查询</el-button
        >
      </div>
      <p>活跃用户 {{ usage.active_users }} · 报告 {{ usage.reports }} · 匹配记录 {{ usage.total }}</p>
      <Chart
        v-if="Object.keys(usage.action_counts).length"
        :labels="Object.keys(usage.action_counts).map((k) => usage?.actions[k] || k)"
        :series="[{ type: 'bar', name: '操作次数', data: Object.values(usage.action_counts) }]"
      />
      <el-table :data="usage.rows"
        ><el-table-column prop="occurred_at" label="时间" /><el-table-column
          prop="account"
          label="用户" /><el-table-column label="操作"
          ><template #default="{ row }">{{
            usage.actions[row.action] || row.action
          }}</template></el-table-column
        ><el-table-column prop="symbol" label="标的" /><el-table-column prop="result" label="结果"
      /></el-table>
      <el-pagination
        v-model:current-page="page"
        :page-size="20"
        :total="usage.total"
        layout="prev,pager,next"
        @current-change="load()"
      />
    </template>
  </section>
</template>
