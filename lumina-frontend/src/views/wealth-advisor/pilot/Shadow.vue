<script setup lang="ts">
import { ref, reactive, onMounted } from 'vue'
import { pilot, errorText, form, percent, stockPattern, type Holding } from '@/api/modules/pilot'
import Chart from './Chart.vue'
const props = defineProps<{ holding: Holding }>()
const emit = defineEmits(['close', 'saved'])
const { id, shadow } = props.holding
const params = reactive({
  up_step: shadow.detail.up_step ?? 3,
  sell_amt: shadow.detail.sell_amount ?? 10,
  down_step: shadow.detail.down_step ?? 3,
  buy_amt: shadow.detail.buy_amount ?? 10,
})
const labels = { up_step: '上涨幅度', sell_amt: '卖出比例', down_step: '下跌幅度', buy_amt: '买入比例' }
const target = ref(shadow.symbol || ''),
  busy = ref(false),
  error = ref('')
const curve = ref<{ dates: string[]; real_returns: number[]; shadow_returns: number[] }>()
async function execute(op: string) {
  busy.value = true
  try {
    const path = '/portfolio/shadow/' + op + '/' + id
    if (op === 'curve') curve.value = await pilot(path)
    else {
      if (op === 'update_grid')
        await pilot(
          path + '?' + new URLSearchParams(Object.entries(params).map(([k, v]) => [k, String(v)])),
          'POST',
        )
      else if (op === 'update_symbol')
        await pilot(path, 'POST', form({ plan_type: 'swap', target_symbol: target.value.toUpperCase() }))
      else await pilot(path, 'POST')
      emit('saved')
    }
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
onMounted(() => {
  if (shadow.active) void execute('curve')
})
</script>
<template>
  <el-dialog
    :model-value="true"
    width="min(700px,96%)"
    :title="'影子计划 · ' + holding.symbol"
    @close="emit('close')"
  >
    <el-alert v-if="error" type="error" :title="error" />
    <div v-loading="busy">
      <template v-if="shadow.active">
        <p>对照标的 {{ shadow.symbol }} · 模拟收益 {{ percent(shadow.pnl) }}</p>
        <Chart
          v-if="curve"
          :labels="curve.dates"
          :series="[
            { name: '实盘', data: curve.real_returns },
            { name: '影子', data: curve.shadow_returns },
          ]"
        />
        <p>{{ shadow.detail.strategy_text }}</p>
        <el-form label-width="120px"
          ><el-form-item v-for="(label, k) in labels" :key="k" :label="label + ' (%)'"
            ><el-input-number v-model="params[k]" :min="0.01" :max="100"
          /></el-form-item>
          <el-form-item><el-button @click="execute('update_grid')">保存网格参数</el-button></el-form-item>
          <el-form-item label="替换标的"
            ><el-input v-model="target" placeholder="600519.SH"
              ><template #append
                ><el-button
                  :disabled="!stockPattern.test(target.toUpperCase())"
                  @click="execute('update_symbol')"
                  >更新</el-button
                ></template
              ></el-input
            ></el-form-item
          >
        </el-form>
      </template>
      <el-button type="primary" @click="execute(shadow.active ? 'deactivate' : 'activate')">{{
        shadow.active ? '关闭影子计划' : '生成并启用模拟计划'
      }}</el-button>
    </div></el-dialog
  >
</template>
