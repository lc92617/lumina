<script setup lang="ts">
import { computed, ref } from 'vue'
import type { Widget } from '@/api/modules/pilot'
import Chart from './Chart.vue'
const props = defineProps<{ widget: Widget }>()
const periods = { day: '日线', week: '周线', month: '月线' }
const period = ref<keyof typeof periods>(
  props.widget.day?.length ? 'day' : props.widget.week?.length ? 'week' : 'month',
)
const records = computed(() => props.widget[period.value] || [])
const series = computed(
  () =>
    props.widget.series?.map((s) => ({
      name: s.name,
      data: s.data,
      type: props.widget.chart_type === 'pie' ? 'pie' : props.widget.chart_type === 'line' ? 'line' : 'bar',
      stack: props.widget.chart_type === 'stacked_bar' ? 'total' : undefined,
    })) || [],
)
</script>
<template>
  <b>{{ widget.title || widget.name }}</b>
  <template v-if="widget.type === 'kline_chart'">
    <el-button
      v-for="(label, key) in periods"
      :key="key"
      :disabled="!widget[key]?.length"
      link
      @click="period = key"
      >{{ label }}</el-button
    >
    <Chart
      :labels="records.map((r) => r.date)"
      :series="[
        {
          type: 'candlestick',
          name: periods[period],
          data: records.map((r) => [r.open, r.close, r.low, r.high]),
        },
      ]"
    />
  </template>
  <Chart v-else :labels="widget.categories || []" :series="series" :pie="widget.chart_type === 'pie'" />
</template>
