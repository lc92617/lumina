/**
 * 路由入口
 */
import { createRouter, createWebHistory } from 'vue-router'
import type { RouteRecordRaw } from 'vue-router'
import { basicRoutes, agentRoutes, systemRoutes, knowledgeRoutes, monitorRoutes, workflowRoutes, promptRoutes, skillRoutes, shareRoutes, costRoutes, budgetRoutes, evaluationRoutes, knowledgeBaseRoutes, notificationRoutes, abTestRoutes, memoryRoutes } from './modules'
import { MODULE_SELECTION_PATH, WEALTH_ADVISOR_PATH, WEALTH_VUE_PATH, wealthPilotDestination } from '@/utils/app-redirect'
import { setupRouterGuards } from './guards'

const routes = [
  {
    path: WEALTH_ADVISOR_PATH,
    alias: ['/apps/wealth-advisor', WEALTH_VUE_PATH],
    name: 'WealthAdvisor',
    component: () => import('@/views/wealth-advisor/index.vue'),
    meta: { title: '智能投顾 AI 助手', requiresAuth: true }
  },
  {
    path: '/',
    component: () => import('@/layouts/DefaultLayout.vue'),
    children: [...agentRoutes, ...systemRoutes, ...knowledgeRoutes, ...monitorRoutes, ...workflowRoutes, ...promptRoutes, ...skillRoutes, ...shareRoutes, ...costRoutes, ...budgetRoutes, ...evaluationRoutes, ...knowledgeBaseRoutes, ...notificationRoutes, ...abTestRoutes, ...memoryRoutes,
      {
        path: '/apps/wealth-pilot',
        name: 'WealthPilot',
        redirect: (to) => {
          window.location.assign(wealthPilotDestination(to.query.next))
          return '/'
        }
      }
    ]
  },
  ...basicRoutes,
  {
    path: MODULE_SELECTION_PATH,
    name: 'ModuleSelection',
    component: () => import('@/views/login/module-selection.vue'),
    meta: { title: '选择模块', requiresAuth: true }
  },
  {
    path: '/:pathMatch(.*)*',
    redirect: '/404'
  }
] as RouteRecordRaw[]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior() {
    const el = document.querySelector('.page-content')
    if (el) el.scrollTop = 0
    return { top: 0 }
  }
})

// 设置路由守卫
setupRouterGuards(router)

export default router
