import { expect, it, vi, afterEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import StockReport from '../pilot/stock/StockReport.vue'

afterEach(() => {
  vi.unstubAllGlobals()
})

it('同页显示八栏，支持锚点、问答、策略切换和换股，离开后取消请求', async () => {
  vi.stubGlobal('localStorage', { getItem: () => 'test' })
  const request = vi.fn(async (url: string, options: RequestInit) => {
    if (url.includes('/reports/'))
      return Response.json({
        ok: true,
        data: {
          symbol: '600519.SH',
          quote: { name: '测试标的', target_low: 123, target_high: 150, forecast_institutions: 4 },
          industry: { level3: '白酒' },
          market: { generated_at: '2026-12-16' },
          score: 81,
          analysis: { company_intro: '<b>测试</b>', swap: [{ code: '000001.SZ', name: '测试候选' }] },
        },
      })
    if (url.includes('/ask-stream/'))
      return new Response('{"type":"chunk","text":"测试回答"}\n{"type":"done"}\n')
    return new Promise<Response>((resolve) => {
      options.signal?.addEventListener('abort', () => resolve(Response.json({ ok: false })))
    })
  })
  vi.stubGlobal('fetch', request)
  const wrapper = mount(StockReport, {
    global: { stubs: { ElButton: true } },
    props: { symbol: '600519.SH' },
  })
  try {
    await flushPromises()
    expect(wrapper.get('#companyIntro').text()).toContain('<b>测试</b>')
    expect(wrapper.get('#headerSub').text()).toContain('白酒')
    expect(wrapper.get('#tagTarget').text()).toContain('¥123.00–150.00 · 4家')
    const links = wrapper.findAll('#sectionNav a')
    expect(links.map((link) => link.text())).toEqual([
      '投顾结论',
      '基本面',
      '财务估值',
      '券商观点',
      '技术形态',
      '事件风险',
      '风险评分',
      '策略工具',
    ])
    for (const link of links) expect(wrapper.find(link.attributes('href')!).exists()).toBe(true)
    await links[2].trigger('click')
    expect(links[2].classes()).toContain('active')
    await wrapper.get('#optBtn').trigger('click')
    expect(wrapper.get('#swap-optimize').classes()).toContain('active')
    await wrapper.get('#reportAiRobot').trigger('click')
    expect(wrapper.get('#reportAiFloat').classes()).toContain('open')
    await wrapper.get('#reportAiQuestion').setValue('测试提问')
    await wrapper.get('#reportAiAskBtn').trigger('click')
    await flushPromises()
    expect(wrapper.get('#reportAiAnswer').text()).toContain('测试回答')
    await wrapper.get('#reportAiClose').trigger('click')
    expect(wrapper.get('#reportAiFloat').classes()).not.toContain('open')
    await wrapper.get('#stockSearchInput').setValue('000001.SZ')
    await wrapper.get('#stockSearchInput').trigger('keydown', { key: 'Enter' })
    expect(wrapper.emitted('navigate')).toEqual([['000001.SZ']])
    for (const [url, options] of request.mock.calls) {
      expect(url).toMatch(/^\/wealth-advisor\/api\/wealth-pilot\//)
      expect(new Headers(options.headers).get('Authorization')).toBe('Bearer test')
    }
  } finally {
    wrapper.unmount()
  }
  expect(request.mock.calls.every(([, options]) => options.signal?.aborted)).toBe(true)
})
