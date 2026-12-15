<script setup lang="ts">
import { computed, ref } from 'vue'
import type { Research } from './useReport'
import { numberText as fmt, percent } from '@/api/modules/pilot'
import Chart from './Chart.vue'
const props = defineProps<{ facts: Research }>()
const selected = ref<keyof typeof groups>('income')
const groups = {
  income: '利润表',
  cashflow: '现金流量表',
  balance: '资产负债表',
  indicators: '关键指标',
}
const statement = computed(() => props.facts.financial_trend?.[selected.value])
const field = ref('营业总收入')
const metric = computed(() => statement.value?.metrics?.[field.value])
const series = computed(
  () => metric.value?.values.map((v) => (metric.value?.unit === 'ratio' && v != null ? v * 100 : v)) || [],
)
const valuation = computed(() => props.facts.financial_trend?.valuation)
</script>
<template>
  <template v-if="valuation"
    ><h3>当前估值 {{ valuation.date }}</h3>
    <p>
      PE (TTM) {{ fmt(valuation.pe_ttm) }}　PB {{ fmt(valuation.pb) }}　EV/EBITDA
      {{ fmt(valuation.ev_ebitda) }}
    </p></template
  >
  <h3>主营构成</h3>
  <div class="grid">
    <div v-for="(label, key) in { product: '产品', region: '地区' }" :key="key">
      <b>{{ label }}</b>
      <div v-for="item in facts.business_composition?.[key]?.items" :key="item.name" class="line">
        {{ item.name }} · {{ percent(item.latest_share == null ? null : item.latest_share * 100) }}
      </div>
    </div>
  </div>
  <h3>财务趋势</h3>
  <div class="row">
    <el-select
      v-model="selected"
      style="width: 180px"
      @change="field = Object.keys(statement?.metrics || {})[0]"
      ><el-option v-for="(_, key) in groups" :key="key" :value="key" :label="groups[key] || key"
    /></el-select>
    <el-select v-model="field" style="width: 280px"
      ><el-option v-for="(_, key) in statement?.metrics" :key="key" :value="key"
    /></el-select>
  </div>
  <template v-if="statement?.periods?.length && metric">
    <Chart
      :labels="statement.periods"
      :series="[{ name: field + (metric.unit === 'ratio' ? ' (%)' : ''), type: 'bar', data: series }]"
    />
    <el-table
      :data="
        statement.periods
          .map((period, index) => ({ period, value: metric?.values[index], yoy: metric?.yoy?.[index] }))
          .reverse()
      "
      max-height="360"
      ><el-table-column prop="period" label="报告期" /><el-table-column :label="field"
        ><template #default="{ row }">{{
          metric?.unit === 'ratio' ? percent(row.value == null ? null : row.value * 100) : fmt(row.value)
        }}</template></el-table-column
      ><el-table-column label="同比"
        ><template #default="{ row }">{{
          percent(row.yoy == null ? null : row.yoy * 100)
        }}</template></el-table-column
      ></el-table
    >
  </template>
  <el-empty v-else description="暂无该指标数据" />
</template>
