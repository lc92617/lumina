interface Candidate {
  name: string
  code: string
  industry: string
  score: number
  tech_score: number
  pe: string
  growth: string
  cap: string
  logic: string
  reason: string
  badge: string
}
interface Highlight {
  icon: string
  category: string
  source: string
  date: string
  title: string
  desc: string
}
interface Risk {
  score?: number
  label?: string
  risk_count?: number
  high_count?: number
  medium_count?: number
  items?: Array<{
    level: number
    name: string
    period: string
    level_text: string
    description: string
  }>
}
interface Analysis {
  recent_news?: Array<Record<string, string>>
  radar?: number[]
  company_intro?: string
  business_scope?: string
  concepts?: string[]
  highlights?: Highlight[]
  risks?: Highlight[]
  financial_risk_summary?: Risk
  top5?: Array<{ title: string; level: string }>
  strategy?: { conclusion?: string; band?: { pos: string } }
  market?: Record<string, string>
  market_allocation_view?: {
    url?: string
    recommended?: Array<Record<string, string>>
  }
  swap?: Candidate[]
  optimize?: Candidate[]
  swap_advice?: string
  optimize_advice?: string
}
export interface StockSnapshot {
  symbol: string
  quote: Record<string, string | number>
  market?: Record<string, string | number>
  industry?: Record<string, string>
  updated_at?: string
  facts?: { news?: Array<Record<string, string>> }
  analysis?: Analysis
  score?: number
  radar?: number[]
  needs_calc?: boolean
}
export function mountReport(
  root: HTMLElement,
  snapshot: StockSnapshot,
  refresh: () => void,
): {
  dispose(): void
  loadAdvisorCommunication(refresh: boolean): void
  askPresetQuestion(question: string): void
  loadBrokerReports(refresh: boolean): void
  syncIndustryAllocation(button: EventTarget | null): void
  switchSwapTab(tab: string, button: EventTarget | null): void
}
