<template>
  <router-view v-if="$route.path === '/login'" />
  <el-container v-else class="layout">
    <el-aside width="220px" class="sidebar">
      <div class="brand">
        <span class="brand-mark">问</span>
        <div>
          <strong>瞎问</strong>
          <small>政策RAG调优测试平台</small>
        </div>
      </div>
      <el-menu router :default-active="$route.path">
        <el-menu-item index="/chat">
          <el-icon><ChatDotRound /></el-icon>
          <span>问答智能体</span>
        </el-menu-item>
        <el-menu-item index="/retrieval">
          <el-icon><Search /></el-icon>
          <span>检索调试</span>
        </el-menu-item>
        <el-menu-item index="/documents">
          <el-icon><Document /></el-icon>
          <span>文档管理</span>
        </el-menu-item>
        <el-menu-item index="/logs">
          <el-icon><Tickets /></el-icon>
          <span>日志管理</span>
        </el-menu-item>
        <el-menu-item index="/pipeline">
          <el-icon><Operation /></el-icon>
          <span>流程监控</span>
        </el-menu-item>
        <el-menu-item index="/tools">
          <el-icon><Tools /></el-icon>
          <span>工具管理</span>
        </el-menu-item>
        <el-menu-item index="/system-settings">
          <el-icon><Setting /></el-icon>
          <span>系统配置</span>
        </el-menu-item>
        <el-menu-item index="/tags">
          <el-icon><CollectionTag /></el-icon>
          <span>标签体系</span>
        </el-menu-item>
        <el-menu-item index="/testsets">
          <el-icon><DataAnalysis /></el-icon>
          <span>测试评估</span>
        </el-menu-item>
      </el-menu>
    </el-aside>
    <el-container>
      <el-header class="topbar">
        <span class="topbar-title">瞎问 - 政策RAG调优测试平台</span>
        <el-button size="small" plain @click="logout">退出</el-button>
      </el-header>
      <el-main>
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup>
import { ChatDotRound, CollectionTag, DataAnalysis, Document, Operation, Search, Setting, Tickets, Tools } from '@element-plus/icons-vue'
import { useRouter } from 'vue-router'
import { clearAuthToken } from './api/auth'

const router = useRouter()

function logout() {
  clearAuthToken()
  router.replace('/login')
}
</script>

<style scoped>
.topbar-title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
