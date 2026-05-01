import { createRouter, createWebHistory } from 'vue-router'
import ChatView from '../views/ChatView.vue'
import DocumentManager from '../views/DocumentManager.vue'
import LoginView from '../views/LoginView.vue'
import LogManager from '../views/LogManager.vue'
import PipelineMonitor from '../views/PipelineMonitor.vue'
import RetrievalDebug from '../views/RetrievalDebug.vue'
import TagExplorer from '../views/TagExplorer.vue'
import TestSetView from '../views/TestSetView.vue'
import ToolManager from '../views/ToolManager.vue'
import SystemSettings from '../views/SystemSettings.vue'
import { isAuthenticated } from '../api/auth'

const routes = [
  { path: '/', redirect: '/chat' },
  { path: '/login', component: LoginView, meta: { public: true } },
  { path: '/chat', component: ChatView },
  { path: '/retrieval', component: RetrievalDebug },
  { path: '/documents', component: DocumentManager },
  { path: '/logs', component: LogManager },
  { path: '/pipeline', component: PipelineMonitor },
  { path: '/tools', component: ToolManager },
  { path: '/system-settings', component: SystemSettings },
  { path: '/tags', component: TagExplorer },
  { path: '/testsets', component: TestSetView },
  { path: '/:pathMatch(.*)*', redirect: '/chat' }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

router.beforeEach((to) => {
  if (to.meta.public) {
    return isAuthenticated() && to.path === '/login' ? '/chat' : true
  }
  if (!isAuthenticated()) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }
  return true
})

export default router
