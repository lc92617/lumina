import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { createI18n } from 'vue-i18n'
import ElementPlus from 'element-plus'
import { Odometer, TrendCharts } from '@element-plus/icons-vue'
import { getRecentTasks, getStats } from '@/api/dashboard'
import AppBreadcrumb from '@/layouts/components/AppBreadcrumb.vue'
import zhCN from '@/locales/zh-CN'
import { useUserStore } from '@/stores'
import appRouter from '@/router'
import { setupRouterGuards } from '../guards'

vi.mock('@/api/dashboard', () => ({
  getStats: vi.fn(async () => ({ agentCount: 1, todayTasks: 0, totalTokens: 0, totalCost: 0 })),
  getRecentTasks: vi.fn(async () => [])
}))

function createTestRouter() {
  const router = createRouter({ history: createMemoryHistory(), routes: appRouter.options.routes })
  setupRouterGuards(router)
  return router
}

describe('仪表盘访问', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    useUserStore().token = 'token'
  })
  afterEach(() => vi.unstubAllGlobals())

  it('未登录用户访问首页仍需登录', async () => {
    useUserStore().token = ''
    const router = createTestRouter()
    await router.push('/')

    expect(router.currentRoute.value.path).toBe('/login')
    expect(router.currentRoute.value.query.redirect).toBe('/')
  })

  it.each(['TENANT_USER', 'CUSTOM_ROLE', undefined])('非管理员 %s 直接打开首页时进入个人中心', async role => {
    useUserStore().userInfo = {
      userId: 2, username: 'member', roles: role ? [role] : undefined, permissions: ['agent:list', 'cost:view']
    }
    const router = createTestRouter()
    await router.replace('/')

    expect(router.currentRoute.value.path).toBe('/profile')
    expect(document.title).toContain('个人中心')
  })

  it.each(['SUPER_ADMIN', 'SYSTEM_ADMIN', 'TENANT_ADMIN'])('%s 保留仪表盘访问权', async role => {
    useUserStore().userInfo = { userId: 1, username: 'manager', roles: ['TENANT_USER', role] }
    const router = createTestRouter()
    await router.push('/')

    expect(router.currentRoute.value.name).toBe('Dashboard')
    expect(document.title).toContain('仪表盘')
  })

  it('普通用户的导航只保留已授权菜单，切换管理员后显示仪表盘', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({ code: 200, data: { tabs: ['agent'] } })))
    const user = useUserStore()
    user.userInfo = { userId: 2, username: 'member', roles: ['TENANT_USER'] }
    user.menus = [
      { name: 'Dashboard', path: '/', title: '仪表盘' },
      { name: 'dashboard', path: '/dashboard', title: '仪表盘' },
      { name: 'knowledge', path: '/knowledge', title: '知识库' },
      { name: 'agent', path: '/agent', title: 'Agent 管理', children: [
        { name: 'home', path: '/', title: '仪表盘' },
        { name: 'tasks', path: 'tasks', title: '异步任务' }
      ] }
    ]
    const router = createTestRouter()
    await router.push('/')
    const i18n = createI18n({
      legacy: false,
      locale: 'zh-CN',
      messages: { 'zh-CN': { ...zhCN, login: { ...zhCN.login, title: 'Lumina' } } }
    })
    const page = mount({ components: { AppBreadcrumb }, template: '<router-view /><AppBreadcrumb />' }, {
      global: {
        plugins: [router, ElementPlus, i18n],
        components: { Odometer, TrendCharts },
        stubs: { AppHeader: true, ElTable: true, LumStatCard: true }
      }
    })
    try {
      await flushPromises()
      expect(page.find('.profile-page').exists()).toBe(true)
      expect(getStats).not.toHaveBeenCalled()
      expect(getRecentTasks).not.toHaveBeenCalled()
      expect(page.text()).not.toContain('仪表盘')
      expect(page.text()).toContain('知识库')
      expect(page.text()).toContain('异步任务')
      expect(page.text()).toContain('财富工作台')
      expect(page.get('.app-breadcrumb').text()).toContain('个人中心')

      user.userInfo = { userId: 1, username: 'manager', roles: ['SUPER_ADMIN'] }
      await router.push('/')
      await flushPromises()
      expect(page.find('.lumina-dashboard').exists()).toBe(true)
      expect(getStats).toHaveBeenCalledOnce()
      expect(getRecentTasks).toHaveBeenCalledOnce()
      expect(page.get('.app-sidebar').text().match(/仪表盘/g)).toHaveLength(1)
      expect(page.get('.app-breadcrumb').text()).toContain('仪表盘')
    } finally {
      page.unmount()
    }
  })
})
