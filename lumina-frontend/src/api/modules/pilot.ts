import { authorizedFetch } from './wealth-advisor'
import { WEALTH_ADVISOR_PATH } from '@/utils/app-redirect'

const root = WEALTH_ADVISOR_PATH + 'api/wealth-pilot'
export const stockPattern = /^[A-Z0-9]{1,10}\.(SH|SZ|SS|BJ|HK)$/
export interface StockMatch {
  code: string
  name: string
}
export interface Holding {
  id: number
  symbol: string
  name: string
  industry: string
  quantity: number
  cost_price: number
  tags: string
  buy_date: string | null
  market_value: number | null
  pnl_pct: number | null
  weight: number
  quote: { price: number | null; change_pct: number | null; date?: string; is_previous_close?: boolean }
  score: number | null
  suggestion: string | null
  shadow: {
    active: boolean
    symbol: string
    type: string
    pnl: number | null
    detail: Record<string, number>
  }
}
export interface Customer {
  name: string
  age: number
  region: string
  suitability_rating: string
  risk_preference: string
  invest_style: string
  average_holding_days: number
  profitable_rate: number
}
export interface Workspace {
  holdings: Holding[]
  customer_profile: Customer
  cash_balance: number
  total_asset: number
  total_pnl: number
  position_ratio: number
}
export function numberText(n: unknown, digits = 2) {
  if (n == null || n === '' || !Number.isFinite(Number(n))) return '—'
  return Number(n).toLocaleString('zh-CN', { minimumFractionDigits: digits, maximumFractionDigits: digits })
}
export function percent(n: unknown) {
  return n == null ? '—' : numberText(n) + '%'
}
export function errorText(e: unknown) {
  return e instanceof Error ? e.message : '请求失败，请重试'
}

async function response(path: string, method: string, body?: unknown, signal?: AbortSignal, visit?: string) {
  const form = body instanceof FormData
  const res = await authorizedFetch(root + path, {
    method,
    signal,
    body: form ? body : JSON.stringify(body),
    headers: {
      ...(body && !form ? { 'Content-Type': 'application/json' } : {}),
      ...(visit ? { 'X-Report-Visit': visit } : {}),
    },
  })
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw Error(
      data.error ||
        (typeof data.detail === 'string'
          ? data.detail
          : res.status === 422
            ? '请检查输入内容'
            : '请求失败（' + res.status + '）'),
    )
  }
  return res
}
export async function calculateReport<T>(symbol: string, signal: AbortSignal) {
  const res = await response('/diagnosis/api/calc-report/' + symbol, 'POST', undefined, signal)
  const result = await res.json()
  if (!result.ok) throw Error(result.error || '计算失败')
  return result as { data: T; score?: number; suggestion?: string }
}
export async function pilot<T>(
  path: string,
  method = 'GET',
  body?: unknown,
  signal?: AbortSignal,
  visit?: string,
): Promise<T> {
  const res = await response(path, method, body, signal, visit)
  if (res.status === 204) return undefined as T
  const json = await res.json()
  if (json.ok === false || json.success === false) throw Error(json.error || json.message || '操作失败')
  return json.data ?? json
}
export function form(values: object) {
  const body = new FormData()
  for (const [key, value] of Object.entries(values)) if (value != null) body.set(key, String(value))
  return body
}
export async function searchStocks(keyword: string, signal: AbortSignal) {
  const rows = await pilot<StockMatch[]>(
    '/diagnosis/api/search-stock?keyword=' + encodeURIComponent(keyword),
    'GET',
    undefined,
    signal,
  )
  const unique = new Map<string, StockMatch>()
  for (const row of rows) {
    const code = row.code.toUpperCase()
    if (stockPattern.test(code)) unique.set(code, { ...row, code })
  }
  return [...unique.values()]
}
export interface Widget {
  type: 'echarts_widget' | 'kline_chart'
  title?: string
  name?: string
  chart_type?: string
  categories?: string[]
  series?: { name: string; data: unknown[] }[]
  day?: Bar[]
  week?: Bar[]
  month?: Bar[]
}
interface Bar {
  date: string
  open: number
  close: number
  low: number
  high: number
}
export interface PilotEvent {
  type: string
  text?: string
  answer?: string
  message?: string
  msg?: string
  error?: string
  chart?: Widget
}
export async function stream(
  path: string,
  body: object,
  signal: AbortSignal,
  handle: (event: PilotEvent) => void,
  visit?: string,
) {
  const res = await response(path, 'POST', body, signal, visit)
  if (!res.body || !res.headers.get('content-type')?.includes('ndjson')) {
    const data = await res.json().catch(() => ({}))
    throw Error(data.error || '未收到流式内容')
  }
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let pending = ''
  function consume(line: string) {
    if (!line.trim()) return
    const event: PilotEvent = JSON.parse(line)
    if (event.type === 'error') throw Error(event.error || event.message || '生成失败')
    handle(event)
  }
  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      const lines = (pending + value).split('\n')
      pending = lines.pop() || ''
      lines.forEach(consume)
    }
    consume(pending)
  } finally {
    await reader.cancel().catch(() => {})
    reader.releaseLock()
  }
}
