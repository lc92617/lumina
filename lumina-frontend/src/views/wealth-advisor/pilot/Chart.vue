<script setup lang="ts">
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { PieChart, LineChart, BarChart, RadarChart, CandlestickChart } from 'echarts/charts'
import {
  GridComponent,
  TooltipComponent,
  LegendComponent,
  RadarComponent,
  DataZoomComponent,
} from 'echarts/components'
import VChart from 'vue-echarts'
use([
  CanvasRenderer,
  PieChart,
  LineChart,
  BarChart,
  RadarChart,
  CandlestickChart,
  GridComponent,
  TooltipComponent,
  LegendComponent,
  RadarComponent,
  DataZoomComponent,
])
defineProps<{
  labels: string[]
  series: { name: string; type?: string; data: unknown[] }[]
  radar?: boolean
  pie?: boolean
}>()
</script>
<template>
  <VChart
    class="chart"
    autoresize
    :option="{
      animation: false,
      tooltip: { trigger: radar || pie ? 'item' : 'axis', renderMode: 'richText' },
      legend: { textStyle: { color: 'inherit' } },
      ...(pie
        ? {}
        : radar
          ? { radar: { indicator: labels.map((name) => ({ name, max: 100 })), radius: '64%' } }
          : {
              grid: { left: 8, right: 16, top: 44, bottom: 32, containLabel: true },
              xAxis: { type: 'category', data: labels },
              yAxis: { type: 'value', scale: true },
              dataZoom: labels.length > 30 ? [{ type: 'inside' }, { height: 14, bottom: 0 }] : [],
            }),
      series: series.map((s) => ({ type: radar ? 'radar' : 'line', showSymbol: false, ...s })),
    }"
  />
</template>
<style scoped>
.chart {
  height: 300px;
  width: 100%;
}
</style>
