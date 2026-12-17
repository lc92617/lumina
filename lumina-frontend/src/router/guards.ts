/**
 * 路由守卫
 */
import type { Router } from 'vue-router'
import NProgress from 'nprogress'
import 'nprogress/nprogress.css'
import { useUserStore, usePermissionStore } from '@/stores'

// 配置 NProgress
NProgress.configure({ showSpinner: false })

export function setupRouterGuards(router: Router) {
  // 前置守卫
  router.beforeEach((to, _from, next) => {
    NProgress.start()

    // 检查是否需要认证
    if (to.meta?.requiresAuth !== false) {
      const userStore = useUserStore()
      const permissionStore = usePermissionStore()

      if (!userStore.isLoggedIn) {
        next({
          path: '/login',
          query: { redirect: to.fullPath }
        })
        return
      }

      // 检查权限
      const permissions = to.meta?.permissions as string[] | undefined
      if (permissions && permissions.length > 0) {
        const hasPermission = permissionStore.hasPermission(permissions)
        if (!hasPermission) {
          next('/404')
          return
        }
      }
    }

    next()
  })

  // 后置守卫
  router.afterEach((to, _from, failure) => {
    if (!failure && to.meta?.title) {
      document.title = `${to.meta.title} - ${import.meta.env.VITE_APP_TITLE}`
    }
    NProgress.done()
  })

  // 错误处理
  router.onError((error) => {
    console.error('路由错误:', error)
    NProgress.done()
  })
}
