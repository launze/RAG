<template>
  <section>
    <div class="page-head">
      <h1 class="page-title">工具管理</h1>
      <el-button :loading="loading" @click="loadTools">刷新</el-button>
    </div>

    <div class="tool-grid">
      <div v-for="tool in tools" :key="tool.name" class="panel tool-card">
        <div class="tool-head">
          <div>
            <strong>{{ tool.label }}</strong>
            <span>{{ tool.name }}</span>
          </div>
          <el-switch
            v-model="tool.enabled"
            :loading="updatingName === tool.name"
            inline-prompt
            active-text="启用"
            inactive-text="禁用"
            @change="(value) => toggleTool(tool, value)"
          />
        </div>
        <p>{{ tool.description }}</p>
        <div class="tool-meta">
          <el-tag size="small" effect="plain">{{ categoryLabel(tool.category) }}</el-tag>
          <span>{{ tool.answer_policy }}</span>
        </div>
        <el-collapse>
          <el-collapse-item title="输入模板">
            <pre>{{ formatJson(tool.input_schema) }}</pre>
          </el-collapse-item>
          <el-collapse-item title="输出模板">
            <pre>{{ formatJson(tool.output_schema) }}</pre>
          </el-collapse-item>
        </el-collapse>
      </div>
    </div>
  </section>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { listTools, updateTool } from '../api/tools'

const tools = ref([])
const loading = ref(false)
const updatingName = ref('')

onMounted(loadTools)

async function loadTools() {
  loading.value = true
  try {
    const response = await listTools()
    tools.value = response.tools || []
  } finally {
    loading.value = false
  }
}

async function toggleTool(tool, enabled) {
  updatingName.value = tool.name
  try {
    const updated = await updateTool(tool.name, { enabled })
    Object.assign(tool, updated)
    ElMessage.success(`${tool.label}已${tool.enabled ? '启用' : '禁用'}`)
  } catch (error) {
    tool.enabled = !enabled
    ElMessage.error(error?.response?.data?.detail || error.message || '更新工具状态失败')
  } finally {
    updatingName.value = ''
  }
}

function categoryLabel(value) {
  const labels = {
    rag: 'RAG',
    metadata: '元数据',
    viewer: '预览',
    operations: '运维',
    external: '外部系统'
  }
  return labels[value] || value
}

function formatJson(value) {
  return JSON.stringify(value || {}, null, 2)
}
</script>

<style scoped>
.page-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: var(--cacp-margin-space-l);
}

.tool-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(360px, 1fr));
  gap: var(--cacp-margin-space-l);
}

.tool-card {
  display: grid;
  gap: var(--cacp-margin-space-m);
  min-width: 0;
}

.tool-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--cacp-margin-space-m);
}

.tool-head div {
  display: grid;
  gap: 4px;
  min-width: 0;
}

.tool-head strong {
  color: var(--el-text-color-primary);
}

.tool-head span,
.tool-card p,
.tool-meta span {
  color: var(--el-text-color-secondary);
  line-height: 1.6;
}

.tool-card p {
  margin: 0;
}

.tool-meta {
  display: flex;
  align-items: flex-start;
  gap: var(--cacp-margin-space-s);
}

pre {
  max-height: 260px;
  margin: 0;
  overflow: auto;
  white-space: pre-wrap;
  line-height: 1.6;
}
</style>
