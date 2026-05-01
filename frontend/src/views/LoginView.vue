<template>
  <section class="login-page">
    <div class="login-panel">
      <div class="brand-row">
        <span class="brand-mark">问</span>
        <div>
          <h1>瞎问</h1>
          <p>政策RAG调优测试平台</p>
        </div>
      </div>
      <el-form @submit.prevent="submit">
        <el-form-item>
          <el-input
            v-model="password"
            type="password"
            show-password
            placeholder="输入系统密码"
            autofocus
            @keyup.enter="submit"
          />
        </el-form-item>
        <el-button type="primary" :loading="loading" class="login-button" @click="submit">登录</el-button>
      </el-form>
    </div>
  </section>
</template>

<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { login, setAuthToken } from '../api/auth'

const router = useRouter()
const route = useRoute()
const password = ref('')
const loading = ref(false)

async function submit() {
  if (!password.value) return
  loading.value = true
  try {
    const response = await login(password.value)
    setAuthToken(response.token)
    await router.replace(route.query.redirect || '/chat')
  } catch {
    ElMessage.error('密码错误')
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-page {
  display: grid;
  min-height: 100vh;
  place-items: center;
  background: var(--el-bg-color-page);
}

.login-panel {
  width: min(380px, calc(100vw - 32px));
  padding: var(--cacp-padding-space-xl);
  border: 1px solid var(--el-border-color);
  border-radius: var(--cacp-border-radius-middle);
  background: var(--el-bg-color);
}

.brand-row {
  display: flex;
  gap: var(--cacp-margin-space-m);
  align-items: center;
  margin-bottom: var(--cacp-margin-space-xl);
}

.brand-row h1 {
  margin: 0;
  color: var(--el-text-color-primary);
  font-size: 16px;
}

.brand-row p {
  margin: var(--cacp-margin-space-xs) 0 0;
  color: var(--el-text-color-secondary);
}

.login-button {
  width: 100%;
}
</style>
