import { afterEach, describe, it, expect, vi } from 'vitest'
import { effectScope } from 'vue'
import { stream, type PilotEvent } from '@/api/modules/pilot'
import { useReport } from '../pilot/useReport'

vi.mock('@/stores', () => ({ useUserStore: () => ({ clearSession: vi.fn() }) }))
afterEach(() => vi.unstubAllGlobals())
describe('Wealth Pilot JSON 与 NDJSON', () => {
  it('合并任意分块的中文和图表并保留末行', async () => {
    vi.stubGlobal('localStorage', { getItem: () => 'test' })
    const bytes = new TextEncoder().encode(
      '{"type":"chunk","text":"中文"}\n{"type":"chart","chart":{"type":"kline_chart"}}\n{"type":"done"}',
    )
    const body = new ReadableStream({
      start(controller) {
        for (const byte of bytes) controller.enqueue(Uint8Array.of(byte))
        controller.close()
      },
    })
    vi.stubGlobal(
      'fetch',
      async () => new Response(body, { headers: { 'content-type': 'application/x-ndjson' } }),
    )
    const events: PilotEvent[] = []
    await stream('/chat/api/send_stream', { message: '测试' }, new AbortController().signal, (e) =>
      events.push(e),
    )
    expect(events.map((e) => e.type)).toEqual(['chunk', 'chart', 'done'])
    expect(events[0].text).toBe('中文')
    expect(events[1].chart?.type).toBe('kline_chart')
  })
  it('首次计算使用返回的分数，单个栏目失败后不丢失已有快照', async () => {
    vi.stubGlobal('localStorage', { getItem: () => 'test' })
    const request = vi.fn(async (path: string) => {
      if (path.includes('/api/v1/reports/'))
        return Response.json({ ok: true, data: { needs_calc: true, analysis: {}, facts: {} } })
      if (path.includes('/calc-report/'))
        return Response.json({ ok: true, score: 70, suggestion: '完成', data: { company_intro: '简介' } })
      if (path.includes('/usage/event')) return new Response(null, { status: 204 })
      return Response.json({ ok: false, error: '数据暂缺' })
    })
    vi.stubGlobal('fetch', request)
    const scope = effectScope()
    try {
      const report = scope.run(() => useReport('600519.SH', true))!
      await vi.waitFor(() => expect(report.snapshot.value?.score).toBe(70))
      expect(request).toHaveBeenCalledTimes(2)
      report.open('finance')
      await vi.waitFor(() => expect(report.error.value).toBe('数据暂缺'))
      expect(report.ai.value.company_intro).toBe('简介')
    } finally {
      scope.stop()
    }
  })
})
