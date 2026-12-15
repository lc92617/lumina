import { onScopeDispose, ref, computed } from 'vue'
import { pilot, errorText, calculateReport } from '@/api/modules/pilot'

export interface Statement {
  periods: string[]
  metrics: Record<string, { values: (number | null)[]; yoy?: number[]; unit?: string }>
}
export interface Research {
  financial_trend?: Partial<Record<'income' | 'cashflow' | 'balance' | 'indicators', Statement>> & {
    valuation?: { date: string; pe_ttm: number; pb: number; ev_ebitda: number }
  }
  business_composition?: Record<string, { items: { name: string; latest_share: number | null }[] }>
}
interface Article {
  title: string
  date?: string
  institution?: string
  url?: string
  rating?: string
  desc?: string
}
interface Candidate {
  code: string
  name: string
  logic?: string
  reason?: string
}
interface Analysis {
  top5?: { title: string; level: string }[]
  factor_insights?: Record<string, string>
  company_intro?: string
  business_scope?: string
  concepts?: string[]
  radar?: number[]
  highlights?: Article[]
  risks?: Article[]
  recent_news?: Article[]
  financial_risk_summary?: {
    score: number
    label: string
    risk_count: number
    items: { name: string; level_text: string; period: string; description: string }[]
  }
  strategy?: {
    conclusion?: string
    short?: { eval: string; support: string; resistance: string }
    long?: { eval: string; logic: string; target: string }
    band?: { buy: string; stop: string; target1: string; target2: string }
  }
  market?: { trend: string; main1: string; main2: string; defense: string; position_control: string }
  swap?: Candidate[]
  optimize?: Candidate[]
  swap_advice?: string
  optimize_advice?: string
  news_summary?: { summary: string }
  broker_summary?: { summary: string }
}
interface Facts extends Research {
  price_history?: {
    stock?: { records: { date: string; open: number; high: number; low: number; close: number }[] }
  }
  broker_reports?: { reports: Article[] }
  techmaster_day?: {
    masters: { name: string; signal_label: string; value: string; summary: string }[]
    conclusion?: string
  }
}
interface Snapshot {
  symbol: string
  score: number
  suggestion: string
  needs_calc: boolean
  quote: {
    name: string
    date: string
    price: number
    change_pct: number
    pe: number
    turnover_rate: number
    market_cap: string
  }
  market: Record<string, unknown>
  industry: Record<string, string>
  radar: number[]
  analysis: Analysis
  facts: Facts
}
export const sections = {
  advisorSummary: '投顾结论',
  fundamental: '基础概览',
  finance: '财务估值',
  'broker-view': '券商观点',
  'tech-shape': '技术形态',
  events: '公司看点',
  score: '风险评分',
  strategy: '投资策略',
}
export type Section = keyof typeof sections
export function useReport(symbol: string, init: boolean) {
  const snapshot = ref<Snapshot>(),
    section = ref<Section>('advisorSummary')
  const busy = ref(false),
    error = ref(''),
    draft = ref('')
  const ai = computed(() => snapshot.value?.analysis || {})
  const facts = computed(() => snapshot.value?.facts || {})
  const curves = ref<{ name: string; points: { date: string; return_pct: number }[] }[]>([])
  const controller = new AbortController()
  const signal = controller.signal
  onScopeDispose(() => controller.abort())
  const visit = Array.from(crypto.getRandomValues(new Uint8Array(16)), (v) =>
    v.toString(16).padStart(2, '0'),
  ).join('')
  const loaded = new Set<Section>()
  async function run(action: () => Promise<void>) {
    if (busy.value) return
    busy.value = true
    error.value = ''
    try {
      await action()
    } catch (e) {
      if (!signal.aborted) error.value = errorText(e)
    } finally {
      busy.value = false
    }
  }
  function module<T>(key: string, method = 'GET', body?: unknown, suffix = '') {
    return pilot<T>('/diagnosis/api/report-ai/' + key + '/' + symbol + suffix, method, body, signal)
  }
  async function loadSection(key: Section, refresh = false) {
    const a = ai.value,
      f = facts.value
    switch (key) {
      case 'advisorSummary':
        if (snapshot.value?.needs_calc) {
          const result = await calculateReport<Analysis>(symbol, signal)
          Object.assign(a, result.data)
          snapshot.value.score = result.score ?? snapshot.value.score
          snapshot.value.suggestion = result.suggestion ?? snapshot.value.suggestion
          snapshot.value.needs_calc = false
        }
        break
      case 'fundamental':
        Object.assign(a, await module('basic'))
        break
      case 'finance':
        Object.assign(f, await module('research-facts'))
        break
      case 'broker-view':
        f.broker_reports = await module('broker-reports', 'GET', undefined, refresh ? '?refresh=true' : '')
        break
      case 'tech-shape':
        Object.assign(f, await module('price-history'))
        f.techmaster_day = await module('techmaster', 'GET', undefined, '?period=day&refresh=' + refresh)
        break
      case 'events':
        Object.assign(a, await module('highlights-risks'))
        break
      case 'score':
        a.financial_risk_summary = await module('financial-risk')
        break
      case 'strategy':
        Object.assign(a, await module('market-swap', 'POST', undefined, '?refresh=' + refresh))
        break
    }
    loaded.add(key)
  }
  function open(key: Section, refresh = false) {
    if (busy.value) return
    section.value = key
    error.value = ''
    void pilot(
      '/api/usage/event',
      'POST',
      { action: 'section', symbol, section: key, visit_id: visit },
      signal,
    ).catch(() => {})
    if (!loaded.has(key) || refresh) void run(() => loadSection(key, refresh))
  }
  function start(force = false) {
    void run(async () => {
      section.value = 'advisorSummary'
      loaded.clear()
      draft.value = ''
      curves.value = []
      snapshot.value = await pilot<Snapshot>(
        '/api/v1/reports/' + symbol + (force || init ? '?init=1' : ''),
        'GET',
        undefined,
        signal,
        visit,
      )
      await loadSection(section.value)
    })
  }
  function enhance(
    kind:
      | 'broker-summary'
      | 'news-summary'
      | 'techmaster-conclusion'
      | 'customer-communication'
      | 'recommendation-reasons',
  ) {
    void run(async () => {
      const a = ai.value
      if (kind === 'customer-communication') {
        if (!loaded.has('events')) await loadSection('events')
        if (!loaded.has('strategy')) await loadSection('strategy')
        const result = await module<{ text: string }>(
          kind,
          'POST',
          { report: { ...a, market_snapshot: snapshot.value?.market }, refresh: true },
          '?refresh=true',
        )
        draft.value = result.text
      } else if (kind === 'broker-summary') a.broker_summary = await module(kind, 'POST')
      else if (kind === 'news-summary') a.news_summary = await module(kind, 'POST')
      else if (kind === 'techmaster-conclusion' && facts.value.techmaster_day) {
        const result = await module<{ conclusion: string }>(kind, 'POST')
        facts.value.techmaster_day.conclusion = result.conclusion
      } else if (kind === 'recommendation-reasons') {
        const result = await module<{
          swap: Record<string, string>
          optimize: Record<string, string>
          advice: string
          optimize_advice: string
        }>(kind)
        a.swap_advice = result.advice
        a.optimize_advice = result.optimize_advice
        for (const item of a.swap || []) item.logic = result.swap?.[item.code] || item.logic
        for (const item of a.optimize || []) item.reason = result.optimize?.[item.code] || item.reason
      }
    })
  }
  function compare(code: string) {
    void run(async () => {
      const result = await module<{ series: typeof curves.value }>(
        'swap-curve',
        'GET',
        undefined,
        '?target_code=' + encodeURIComponent(code),
      )
      curves.value = result.series
    })
  }
  start()
  return { visit, snapshot, section, ai, facts, busy, error, draft, curves, open, start, enhance, compare }
}
