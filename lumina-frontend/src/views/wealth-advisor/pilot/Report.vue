<script setup lang="ts">
import { computed } from 'vue'
import { numberText as fmt, percent } from '@/api/modules/pilot'
import { sections, useReport } from './useReport'
import Chart from './Chart.vue'
import Dialogue from './Dialogue.vue'
import Financials from './Financials.vue'
const props = defineProps<{ symbol: string; init: boolean }>()
const { visit, snapshot, section, ai, facts, busy, error, draft, curves, open, start, enhance, compare } =
  useReport(props.symbol, props.init)
const factors = ['valuation', 'quality', 'safety', 'growth', 'expectation', 'trend']
const records = computed(() => facts.value.price_history?.stock?.records || [])
const radar = computed(() => (ai.value.radar?.length ? ai.value.radar : snapshot.value?.radar))
const risk = computed(() => ai.value.financial_risk_summary)
const priceDates = computed(() =>
  [...new Set(curves.value.flatMap((s) => s.points.map((p) => p.date)))].sort(),
)
const prices = computed(() =>
  curves.value.map((s) => {
    const points = new Map(s.points.map((p) => [p.date, p.return_pct]))
    return { name: s.name, data: priceDates.value.map((date) => points.get(date) ?? null) }
  }),
)
</script>
<template>
  <el-alert v-if="error" type="error" :closable="false"
    >{{ error }} <el-button link @click="snapshot ? open(section, true) : start()">重试</el-button></el-alert
  >
  <section v-if="!snapshot && busy" class="panel" role="status">
    正在加载 {{ symbol }} 行情和诊断报告…
  </section>
  <template v-if="snapshot">
    <section class="panel">
      <div class="row">
        <h2>{{ snapshot.quote.name || symbol }}</h2>
        <small>{{ symbol }} · {{ snapshot.quote.date }}</small
        ><strong :class="snapshot.quote.change_pct > 0 ? 'up' : 'down'"
          >{{ fmt(snapshot.quote.price) }}　{{ percent(snapshot.quote.change_pct) }}</strong
        >
        <el-button :disabled="busy" @click="start(true)">重新诊断</el-button>
      </div>
      <div class="row muted">
        <span>市盈率 {{ fmt(snapshot.quote.pe) }}</span
        ><span>换手率 {{ percent(snapshot.quote.turnover_rate) }}</span
        ><span>市值 {{ snapshot.quote.market_cap ?? '—' }}</span
        ><span>20 日主力净流 {{ snapshot.market?.main_net_flow_20d_text || '—' }}</span>
      </div>
    </section>
    <nav class="row">
      <el-button
        v-for="(label, key) in sections"
        :key="key"
        :disabled="busy"
        :type="key === section ? 'primary' : 'default'"
        @click="open(key)"
        >{{ label }}</el-button
      >
    </nav>
    <section class="panel">
      <div class="row">
        <h3>{{ sections[section] }}</h3>
        <small v-if="busy">更新中…</small
        ><el-button v-else-if="section !== 'advisorSummary'" link type="primary" @click="open(section, true)"
          >刷新</el-button
        >
      </div>
      <template v-if="section === 'advisorSummary'">
        <div class="grid">
          <div>
            <h2>综合评分 {{ snapshot.score || '—' }}</h2>
            <p>{{ snapshot.suggestion || '暂无综合结论' }}</p>
            <p>{{ ai.strategy?.conclusion }}</p>
            <div v-for="item in ai.top5?.slice(0, 5)" :key="item.title" class="line">
              <el-tag>{{ item.level }}</el-tag> {{ item.title }}
            </div>
            <el-button :loading="busy" @click="enhance('customer-communication')">生成客户沟通要点</el-button>
            <p class="draft">{{ draft }}</p>
            <small>仅作内部参考，客户沟通前请由投顾审核。</small>
          </div>
          <Chart
            v-if="radar?.length === 6"
            radar
            :labels="['估值', '质量', '安全', '成长', '预期', '趋势']"
            :series="[{ name: '投顾六维评分', data: [radar] }]"
          /></div
      ></template>
      <template v-if="section === 'fundamental'"
        ><b>{{
          Object.values(snapshot.industry || {})
            .filter(Boolean)
            .join(' / ')
        }}</b>
        <p>{{ ai.company_intro }}</p>
        <div v-if="ai.factor_insights" class="grid">
          <p v-for="factor in factors" :key="factor">{{ ai.factor_insights[factor] }}</p>
        </div>
        <h3>主营业务</h3>
        <p>{{ ai.business_scope }}</p>
        <el-tag v-for="tag in ai.concepts" :key="tag">{{ tag }}</el-tag></template
      >
      <Financials v-if="section === 'finance'" :facts="facts" />
      <template v-if="section === 'broker-view'">
        <el-button :disabled="busy" @click="enhance('broker-summary')">总结券商观点</el-button>
        <p>{{ ai.broker_summary?.summary }}</p>
        <div v-for="r in facts.broker_reports?.reports" :key="r.title" class="line">
          <small>{{ r.date }}　{{ r.institution }}　{{ r.rating }}</small
          ><br /><a
            v-if="r.url && /^https?:\/\//i.test(r.url)"
            :href="r.url"
            target="_blank"
            rel="noopener noreferrer"
            >{{ r.title }}</a
          ><b v-else>{{ r.title }}</b>
        </div>
        <el-empty v-if="!busy && !facts.broker_reports?.reports?.length" description="近一个月暂无研报"
      /></template>
      <template v-if="section === 'tech-shape'">
        <Chart
          v-if="records.length"
          :labels="records.map((r) => r.date)"
          :series="[
            { name: '日线', type: 'candlestick', data: records.map((r) => [r.open, r.close, r.low, r.high]) },
          ]"
        />
        <div class="grid masters">
          <div v-for="m in facts.techmaster_day?.masters" :key="m.name" class="line">
            <b>{{ m.name }} · {{ m.signal_label }}</b>
            <p>{{ m.value }} {{ m.summary }}</p>
          </div>
        </div>
        <el-button v-if="facts.techmaster_day" :disabled="busy" @click="enhance('techmaster-conclusion')"
          >生成形态结论</el-button
        >
        <p>{{ facts.techmaster_day?.conclusion }}</p>
      </template>
      <template v-if="section === 'events'">
        <div class="grid">
          <div v-for="(list, label) in { 近期亮点: ai.highlights, 近期风险: ai.risks }" :key="label">
            <h3>{{ label }}</h3>
            <div v-for="item in list" :key="item.title">
              <b>{{ item.title }}</b>
              <p>{{ item.desc }}</p>
            </div>
          </div>
        </div>
        <el-button :disabled="busy" @click="enhance('news-summary')">总结近期新闻</el-button>
        <p>{{ ai.news_summary?.summary }}</p>
        <div v-for="item in ai.recent_news" :key="item.title" class="line">
          {{ item.date }}　{{ item.title }}
        </div>
      </template>
      <template v-if="section === 'score'">
        <h3>{{ risk?.label }} · 风险分 {{ risk?.score ?? '—' }} · 风险项 {{ risk?.risk_count ?? '—' }}</h3>
        <div v-for="item in risk?.items" :key="item.name" class="line">
          <b>{{ item.name }} · {{ item.level_text }}</b> {{ item.period }}
          <p>{{ item.description }}</p>
        </div>
      </template>
      <template v-if="section === 'strategy'">
        <p>{{ ai.strategy?.conclusion }}</p>
        <div class="grid">
          <div>
            <b>短线</b>
            <p>{{ ai.strategy?.short?.eval }}</p>
            支撑 {{ ai.strategy?.short?.support }} · 压力 {{ ai.strategy?.short?.resistance }}
          </div>
          <div>
            <b>中线</b>
            <p>{{ ai.strategy?.long?.eval }}</p>
            {{ ai.strategy?.long?.logic }}
          </div>
          <div>
            <b>市场趋势</b>
            <p>{{ ai.market?.trend }}</p>
            {{ ai.market?.main1 }} · {{ ai.market?.main2 }}
          </div>
        </div>
        <p v-if="ai.strategy?.band">
          波段参考 · 买入 {{ ai.strategy.band.buy }} · 目标 {{ ai.strategy.band.target1 }} /
          {{ ai.strategy.band.target2 }} · 止损 {{ ai.strategy.band.stop }}
        </p>
        <el-button :disabled="busy" @click="enhance('recommendation-reasons')">生成对比理由</el-button>
        <div v-for="(list, label) in { 换股候选: ai.swap, 组合调优: ai.optimize }" :key="label">
          <h3>{{ label }}</h3>
          <p>{{ label === '换股候选' ? ai.swap_advice : ai.optimize_advice }}</p>
          <div v-for="item in list" :key="item.code" class="line">
            <b>{{ item.name }} {{ item.code }}</b> {{ item.logic || item.reason }}
            <el-button link type="primary" :disabled="busy" @click="compare(item.code)">收益对比</el-button>
          </div>
        </div>
        <Chart v-if="prices.length" :labels="priceDates" :series="prices" />
      </template>
    </section>
    <Dialogue :visit="visit" :symbol="symbol" />
  </template>
</template>
<style scoped>
strong {
  font-size: 22px;
}
.draft {
  white-space: pre-line;
}
.masters.grid {
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 300px), 1fr));
}
a {
  color: var(--lumina-primary);
}
</style>
