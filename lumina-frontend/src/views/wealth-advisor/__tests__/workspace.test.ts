import { describe, it, expect, vi, afterEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createRouter, createMemoryHistory } from 'vue-router'
import ElementPlus from 'element-plus'
import { effectScope, reactive } from 'vue'
import { useChat, newThread } from '../useChat'
import Pilot from '../Pilot.vue'
import Workspace from '../index.vue'
import { ACCESS_CHANGED } from '@/api/modules/wealth-advisor'

vi.mock('@/stores', () => ({ useAppStore: () => ({ theme: 'light' }) }))

async function open(tabs: string[], tab: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: Workspace },
      { path: '/profile', component: { template: '<div>个人资料</div>' } },
    ],
  })
  await router.push({ path: '/', query: { tab } })
  vi.stubGlobal('localStorage', { getItem: () => 'test' })
  const request = vi.fn(async (url: string, _options: RequestInit) => {
    if (url.endsWith('/access'))
      return Response.json({
        code: 200,
        data: { tabs, username: '测试用户', userId: '1', tenantId: '2', administrator: false },
      })
    if (url.endsWith('/session')) return new Response(null, { status: 204 })
    return new Response(
      'data: {"event":"content_delta","delta":"**回答**<script>alert(1)</script>"}\n\ndata: {"event":"done"}\n\n',
    )
  })
  vi.stubGlobal('fetch', request)
  const page = mount(Workspace, { global: { plugins: [router, ElementPlus] } })
  await flushPromises()
  return { page, request, router }
}
afterEach(() => {
  vi.unstubAllGlobals()
})
describe('财富工作台', () => {
  it('点击账号进入个人中心', async () => {
    const { page, router } = await open(['agent'], 'agent')
    try {
      await page.get('a[aria-label="测试用户 · 个人中心"]').trigger('click')
      await flushPromises()
      expect(router.currentRoute.value.path).toBe('/profile')
    } finally {
      page.unmount()
    }
  })

  it('未授权时隐藏所有业务入口', async () => {
    const { page } = await open([], 'agent')
    expect(page.text()).toContain('没有财富工作台访问权限')
    expect(page.find('nav').exists()).toBe(false)
    await flushPromises()
    page.unmount()
  })
  it('按权限回退并在权限收回时关闭工作区', async () => {
    const tabs = ['agent', 'wealth-pilot']
    const { page, router } = await open(tabs, 'research')
    expect(router.currentRoute.value.query.tab).toBe('agent')
    expect(page.findAll('nav button')).toHaveLength(3)
    expect(page.text()).toContain('个股AI分析')
    tabs.splice(0)
    window.dispatchEvent(new Event(ACCESS_CHANGED))
    await flushPromises()
    expect(page.find('nav').exists()).toBe(false)
    await flushPromises()
    page.unmount()
  })
  it('工作台沿用 agent 路由，入口跟随权限并可直接切换场景', async () => {
    const tabs = ['agent', 'research', 'wealth-pilot']
    const { page, router } = await open(tabs, 'agent')
    try {
      expect(page.get('nav [aria-current]').text()).toBe('工作台')
      expect(page.get('option[value="agent"]').text()).toBe('工作台')
      expect(page.findAll('.feature-strip a')).toHaveLength(3)
      expect(page.get('.stock').attributes('href')).toContain('tab=stock-analysis')
      expect(page.get('.feature-list').text()).toContain('Wealth Pilot')
      expect(page.get('.feature-list').text()).not.toContain('财富智库')
      tabs.pop()
      window.dispatchEvent(new Event(ACCESS_CHANGED))
      await flushPromises()
      expect(page.findAll('.feature-strip a')).toHaveLength(1)
      await page.get('.feature-strip a').trigger('click')
      await flushPromises()
      expect(router.currentRoute.value.query.tab).toBe('research')
      expect(page.text()).toContain('智能投研分析')
      expect(page.find('.trial-grid').exists()).toBe(false)
    } finally {
      page.unmount()
    }
  })
  it('试用功能支持多选、去重、移除和手动编辑，提交时携带引用', async () => {
    const { page, request } = await open(['agent'], 'agent')
    try {
      expect(page.find('.feature-strip').exists()).toBe(false)
      const cards = page.findAll('.trial-grid button')
      expect(cards).toHaveLength(3)
      await cards[0].trigger('click')
      await cards[0].trigger('click')
      await cards[1].trigger('click')
      expect(page.findAll('.mentions button')).toHaveLength(2)
      expect(page.get('[title="发送"]').attributes('disabled')).toBeDefined()
      await page.findAll('.prompts button')[1].trigger('click')
      const input = page.get('textarea')
      expect(input.element.value).toBe('@东财MCP @进门财经MCP 贵州茅台近期券商研报观点')
      await page.get('[aria-label="移除引用 @东财MCP"]').trigger('click')
      expect(input.element.value).toBe('@进门财经MCP 贵州茅台近期券商研报观点')
      await input.setValue('查一下市场热点')
      expect(page.find('.mentions').exists()).toBe(false)
      await cards[2].trigger('click')
      await page.get('[title="发送"]').trigger('click')
      await flushPromises()
      expect(JSON.parse(String(request.mock.calls[1][1].body)).message).toBe('@阿发牛智能体 查一下市场热点')
      expect(page.find('.trial-grid').exists()).toBe(false)
      await page.get('.chat-head button').trigger('click')
      await flushPromises()
      expect(page.get('textarea').element.value).toBe('')
      expect(page.find('.trial-grid').exists()).toBe(true)
      expect(page.find('article').exists()).toBe(false)
    } finally {
      page.unmount()
    }
  })
  it('快捷问题先填入，确认发送才调用同域 SSE，隔离会话并安全展示 Markdown', async () => {
    const { page, request } = await open(['agent', 'research'], 'agent')
    await page.get('.prompts button').trigger('click')
    const input = page.get('textarea')
    expect(input.element.value).toBe('分析一下贵州茅台')
    await input.trigger('keydown', { key: 'Enter', shiftKey: true })
    await input.trigger('keydown', { key: 'Enter', isComposing: true })
    expect(request).toHaveBeenCalledTimes(1)
    await input.trigger('keydown', { key: 'Enter' })
    await flushPromises()
    expect(request.mock.calls[1][0]).toContain('/wealth-advisor/api/agent/')
    expect(page.get('article strong').text()).toBe('回答')
    expect(page.find('article script').exists()).toBe(false)
    await page.findAll('nav button')[1].trigger('click')
    await flushPromises()
    expect(page.text()).toContain('智能投研分析')
    expect(page.find('article').exists()).toBe(false)
    await page.findAll('nav button')[0].trigger('click')
    await flushPromises()
    expect(page.get('article strong').text()).toBe('回答')
    await page.get('[title="新对话"]').trigger('click')
    expect(page.find('article').exists()).toBe(false)
    await flushPromises()
    page.unmount()
  })

  it('个股深链直接使用 Vue JSON 报告', async () => {
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: Pilot }] })
    await router.push('/?tab=stock-analysis&analysisSymbol=600519.sh')
    vi.stubGlobal('localStorage', { getItem: () => 'test' })
    const request = vi.fn(async () =>
      Response.json({
        ok: true,
        data: {
          symbol: '600519.SH',
          quote: { name: '测试标的' },
          score: 77,
          analysis: {},
          facts: {},
        },
      }),
    )
    vi.stubGlobal('fetch', request)
    const page = mount(Pilot, { props: { analysis: true }, global: { plugins: [router, ElementPlus] } })
    try {
      await vi.waitFor(() => expect(page.text()).toContain('测试标的'))
      expect(request).toHaveBeenCalledWith(
        '/wealth-advisor/api/wealth-pilot/api/v1/reports/600519.SH?init=1',
        expect.objectContaining({ method: 'GET' }),
      )
      expect(page.find('iframe').exists()).toBe(false)
      expect(page.find('a[href^="/wealth-advisor-react"]').exists()).toBe(false)
    } finally {
      page.unmount()
    }
  })
  it('持仓页通过 Bearer 接口读取空仓，不建立嵌入会话', async () => {
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: Pilot }] })
    await router.push('/?tab=wealth-pilot')
    vi.stubGlobal('localStorage', { getItem: () => 'test' })
    const request = vi.fn(async (_url: string, _options: RequestInit) =>
      Response.json({
        ok: true,
        data: {
          customer_profile: { name: '测试客户' },
          holdings: [],
          total_asset: 200,
          cash_balance: 200,
          total_pnl: 0,
          position_ratio: 0,
        },
      }),
    )
    vi.stubGlobal('fetch', request)
    const page = mount(Pilot, {
      props: { analysis: false },
      global: { plugins: [router, ElementPlus], stubs: { ElTable: true } },
    })
    try {
      await flushPromises()
      expect(request).toHaveBeenCalledTimes(1)
      const [path, options] = request.mock.calls[0]
      expect(path).toBe('/wealth-advisor/api/wealth-pilot/api/v1/workspace')
      expect(new Headers(options.headers).get('Authorization')).toBe('Bearer test')
      expect(page.text()).toContain('测试客户')
      expect(page.text()).not.toContain('使用统计')
      expect(page.find('a[href^="/wealth-advisor-react"]').exists()).toBe(false)
      expect(page.find('iframe').exists()).toBe(false)
    } finally {
      page.unmount()
    }
  })
  it('离开会话时中止流式请求', async () => {
    vi.stubGlobal('localStorage', { getItem: () => 'test' })
    let aborted = false
    vi.stubGlobal(
      'fetch',
      (_: string, opts: RequestInit) =>
        new Promise((_, reject) => {
          opts.signal?.addEventListener('abort', () => {
            aborted = true
            reject(new DOMException('Abort', 'AbortError'))
          })
        }),
    )
    const scope = effectScope()
    const thread = reactive(newThread())
    const chat = scope.run(() => useChat('agent', thread))!
    const task = chat.send('测试')
    scope.stop()
    await task
    expect(aborted).toBe(true)
    expect(thread.messages[1].content).toBe('已停止生成')
  })
})
