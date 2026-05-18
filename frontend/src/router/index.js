import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  {
    path: '/',
    name: 'Home',
    component: () => import('@/views/Home.vue')
  },
  {
    path: '/review/:taskId',
    name: 'Review',
    component: () => import('@/views/Review.vue')
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

export default router
