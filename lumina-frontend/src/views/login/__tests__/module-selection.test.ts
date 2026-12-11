// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import ModuleSelection from '../module-selection.vue'
import { listAccessibleModules } from '@/api/modules/user'
import { enterWealthAdvisor } from '@/utils/app-redirect'
import type { PermissionModuleCode } from '@/types/api'

const { replace, redirect } = vi.hoisted(() => ({
  replace: vi.fn(),
  redirect: '/wealth-advisor/?tab=agent'
}))
vi.mock('vue-router', () => ({
  useRoute: () => ({ query: { redirect } }),
  useRouter: () => ({ replace })
}))
vi.mock('vue-i18n', () => ({ useI18n: () => ({ t: (key: string) => key }) }))
vi.mock('@/stores', () => ({ useUserStore: () => ({ token: 'token' }) }))
vi.mock('@/api/modules/user', () => ({ listAccessibleModules: vi.fn() }))
vi.mock('@/utils/app-redirect', async importOriginal => ({
  ...await importOriginal<typeof import('@/utils/app-redirect')>(),
  enterWealthAdvisor: vi.fn()
}))

function mountPage(codes: PermissionModuleCode[]) {
  vi.mocked(listAccessibleModules).mockResolvedValue({ code: 200, msg: '', data: codes, timestamp: 0 })
  return mount(ModuleSelection, { global: { stubs: ['el-icon', 'el-button'] } })
}

describe('post-login module selection', () => {
  beforeEach(() => vi.clearAllMocks())
  afterEach(() => vi.unstubAllGlobals())

  it('opens Lumina directly when it is the only module', async () => {
    const fetchAccess = vi.fn()
    vi.stubGlobal('fetch', fetchAccess)
    const page = mountPage(['lumina'])
    await flushPromises()

    expect(replace).toHaveBeenCalledWith('/')
    expect(fetchAccess).not.toHaveBeenCalled()
    page.unmount()
  })

  it('opens the only available workspace and forwards the requested tab', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ code: 200, data: { tabs: ['agent'] } })
    }))
    const page = mountPage(['ai-wealth-advisor-agent'])
    await flushPromises()

    expect(enterWealthAdvisor).toHaveBeenCalledWith(redirect)
    expect(replace).not.toHaveBeenCalled()
    page.unmount()
  })

  it('waits for the user to choose when both modules are accessible', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ code: 200, data: { tabs: ['agent'] } })
    }))
    const page = mountPage(['lumina', 'ai-wealth-advisor-agent'])
    await flushPromises()

    const cards = page.findAll('.module-card')
    expect(cards).toHaveLength(2)
    expect(replace).not.toHaveBeenCalled()
    await cards[0].trigger('click')
    expect(replace).toHaveBeenCalledWith('/')
    page.unmount()
  })

  it.each([403, 404])('opens Lumina when Wealth Advisor is unavailable (%s)', async (status) => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ status }))
    const page = mountPage(['lumina', 'ai-wealth-advisor-agent'])
    await flushPromises()

    expect(replace).toHaveBeenCalledWith('/')
    page.unmount()
  })

  it('shows an empty state when there are no accessible modules', async () => {
    const page = mountPage([])
    await flushPromises()

    expect(page.text()).toContain('moduleSelection.empty')
    expect(replace).not.toHaveBeenCalled()
    page.unmount()
  })
})
