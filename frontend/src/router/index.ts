import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/', redirect: '/workitems' },
  { path: '/workitems', component: () => import('../views/Workitems.vue'), meta: { title: '任务/缺陷' } },
  { path: '/batch', component: () => import('../views/BatchCreate.vue'), meta: { title: '批量创建' } },
  { path: '/templates', component: () => import('../views/Templates.vue'), meta: { title: '模板管理' } },
  { path: '/push-rules', component: () => import('../views/PushRules.vue'), meta: { title: '推送规则' } },
  { path: '/logs', component: () => import('../views/Logs.vue'), meta: { title: '执行日志' } },
  { path: '/settings', component: () => import('../views/Settings.vue'), meta: { title: '设置' } },
]

export default createRouter({
  history: createWebHistory(),
  routes,
})
