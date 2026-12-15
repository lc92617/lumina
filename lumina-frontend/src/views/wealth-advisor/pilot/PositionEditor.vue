<script setup lang="ts">
import { ref, reactive, onUnmounted } from 'vue'
import {
  pilot,
  stockPattern,
  searchStocks,
  errorText,
  type Holding,
  type StockMatch,
} from '@/api/modules/pilot'
const props = defineProps<{ holding: Holding | null; holdings: Holding[] }>()
const emit = defineEmits(['close', 'saved'])
const h = props.holding
const symbol = ref(h?.symbol || ''),
  name = ref(h?.name || ''),
  industry = ref(h?.industry || '')
const values = reactive({
  quantity: h?.quantity ?? 0,
  cost_price: h?.cost_price ?? 0,
  tags: h?.tags || '',
  buy_date: h?.buy_date || null,
})
const items = ref<StockMatch[]>([]),
  busy = ref(false),
  error = ref('')
let search: AbortController | undefined
onUnmounted(() => search?.abort())
async function lookup(text: string) {
  search?.abort()
  const controller = (search = new AbortController())
  items.value = []
  if (!text.trim()) return
  try {
    const rows = await searchStocks(text.trim(), controller.signal)
    if (!controller.signal.aborted) items.value = rows
  } catch (e) {
    if (!controller.signal.aborted) error.value = errorText(e)
  }
}
async function price() {
  if (!values.buy_date || !symbol.value) return
  busy.value = true
  error.value = ''
  try {
    const result = await pilot<{ close: number }>(
      '/api/historical-price/' + symbol.value + '/' + values.buy_date,
    )
    values.cost_price = result.close
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
async function save() {
  if (!stockPattern.test(symbol.value)) return (error.value = '请选择有效标的')
  if (!h && props.holdings.some((item) => item.symbol === symbol.value))
    return (error.value = '已有该标的，请在持仓明细中调整')
  busy.value = true
  try {
    if (h) await pilot('/api/v1/holdings/' + h.id, 'PUT', values)
    else
      await pilot('/api/v1/holdings', 'POST', {
        ...values,
        symbol: symbol.value,
        name: name.value,
        industry: industry.value,
      })
    emit('saved')
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <el-dialog
    :model-value="true"
    :title="h ? '调整持仓 · ' + h.symbol : '新增客户持仓'"
    width="min(480px,94%)"
    @close="emit('close')"
  >
    <el-form label-width="88px" :disabled="busy">
      <template v-if="!h">
        <el-form-item label="标的"
          ><el-select
            v-model="symbol"
            filterable
            remote
            :remote-method="lookup"
            placeholder="输入代码或名称搜索"
            @change="name = items.find((i) => i.code === symbol)?.name || ''"
            ><el-option
              v-for="i in items"
              :key="i.code"
              :value="i.code"
              :label="i.name + ' ' + i.code" /></el-select
        ></el-form-item>
        <el-form-item label="行业"><el-input v-model="industry" maxlength="60" /></el-form-item>
      </template>
      <el-form-item label="数量"
        ><el-input-number v-model="values.quantity" :min="0" :precision="0"
      /></el-form-item>
      <el-form-item label="买入日期"
        ><el-date-picker v-model="values.buy_date" type="date" value-format="YYYY-MM-DD"
      /></el-form-item>
      <el-form-item label="成本价"
        ><el-input-number v-model="values.cost_price" :precision="4" /><el-button
          link
          type="primary"
          :disabled="!values.buy_date || !symbol"
          @click="price"
          >取收盘价</el-button
        ></el-form-item
      >
      <el-form-item label="标签"><el-input v-model="values.tags" maxlength="200" /></el-form-item>
      <el-alert v-if="error" type="error" :title="error" :closable="false" />
    </el-form>
    <template #footer
      ><el-button @click="emit('close')">取消</el-button
      ><el-button type="primary" :loading="busy" @click="save">保存</el-button></template
    >
  </el-dialog>
</template>
