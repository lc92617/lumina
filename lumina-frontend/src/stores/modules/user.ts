/**
 * 用户状态管理
 */
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { UserInfo } from '@/types/api'
import { login as loginApi, getUserInfo, logout as logoutApi } from '@/api/modules/user'
import { setToken, removeToken } from '@/utils'
import { getUserMenus, type MenuVO } from '@/api/modules/menu'

const dashboardRoles = new Set(['SUPER_ADMIN', 'SYSTEM_ADMIN', 'TENANT_ADMIN'])

export const useUserStore = defineStore('user', () => {
  const token = ref<string>('')
  const userInfo = ref<UserInfo | null>(null)
  const menus = ref<MenuVO[]>([])

  /**
   * 是否已登录
   */
  const isLoggedIn = computed(() => !!token.value)

  const canViewDashboard = computed(() => {
    const roles = userInfo.value?.roles
    return Array.isArray(roles) && roles.some(role => dashboardRoles.has(role))
  })

  /**
   * 登录
   */
  const login = async (username: string, password: string, tenantId?: number) => {
    const res = await loginApi(tenantId === undefined ? { username, password } : { username, password, tenantId })
    token.value = res.data.token
    setToken(res.data.token)
    // 后端 LoginVO 是扁平结构（roles/permissions 在顶层），直接作为 userInfo
    userInfo.value = res.data as any
    await loadMenus()
  }

  /**
   * 加载动态菜单
   */
  const loadMenus = async () => {
    try {
      const res = await getUserMenus()
      menus.value = res.data || []
    } catch {
      menus.value = []
    }
  }

  /**
   * 获取用户信息
   */
  const getUserInfoAction = async () => {
    const res = await getUserInfo()
    userInfo.value = res.data
    await loadMenus()
  }

  /**
   * 登出
   */
  const clearSession = () => {
    token.value = ''
    removeToken()
    userInfo.value = null
    menus.value = []
  }

  const logout = async () => {
    try {
      await logoutApi()
    } finally {
      clearSession()
    }
  }

  return {
    token,
    userInfo,
    menus,
    isLoggedIn,
    canViewDashboard,
    login,
    loadMenus,
    getUserInfoAction,
    logout,
    clearSession
  }
}, {
  persist: {
    key: 'lumina-user',
    storage: localStorage,
    paths: ['token', 'userInfo', 'menus']
  }
})
