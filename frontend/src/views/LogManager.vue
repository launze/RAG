<template>
  <section>
    <h1 class="page-title">日志管理</h1>

    <div class="toolbar log-toolbar">
      <el-input
        v-model="filters.keyword"
        clearable
        class="keyword-input"
        placeholder="检索问题、文件名、摘要、状态或错误信息"
        @keyup.enter="searchLogs"
      >
        <template #prefix>
          <el-icon><Search /></el-icon>
        </template>
      </el-input>
      <el-select v-model="filters.module" clearable placeholder="全部模块" class="filter-select" @change="searchLogs">
        <el-option label="问答智能体" value="chat" />
        <el-option label="检索调试" value="retrieval" />
        <el-option label="文档管理" value="documents" />
      </el-select>
      <el-select v-model="filters.level" clearable placeholder="全部级别" class="filter-select" @change="searchLogs">
        <el-option label="普通" value="info" />
        <el-option label="提醒" value="warning" />
        <el-option label="错误" value="error" />
      </el-select>
      <el-select v-model="filters.status" clearable placeholder="全部状态" class="filter-select" @change="searchLogs">
        <el-option label="成功" value="completed" />
        <el-option label="部分完成" value="completed_with_errors" />
        <el-option label="失败" value="failed" />
        <el-option label="已初始化" value="initialized" />
        <el-option label="已清空" value="cleared" />
      </el-select>
      <el-date-picker
        v-model="timeRange"
        type="datetimerange"
        range-separator="至"
        start-placeholder="开始时间"
        end-placeholder="结束时间"
        value-format="YYYY-MM-DDTHH:mm:ss"
        class="time-range"
        @change="searchLogs"
      />
      <el-button type="primary" :loading="loading" @click="searchLogs">查询</el-button>
      <el-button :icon="Refresh" :loading="loading" @click="loadLogs" />
    </div>

    <div class="panel log-summary">
      <span>当前结果 {{ total }} 条</span>
      <span>问答 {{ currentCounts.chat || 0 }}</span>
      <span>检索 {{ currentCounts.retrieval || 0 }}</span>
      <span>文档 {{ currentCounts.documents || 0 }}</span>
      <span>错误 {{ currentLevelCounts.error || 0 }}</span>
      <span>平均耗时 {{ averageDuration }}</span>
    </div>

    <div class="panel table-panel">
      <el-table :data="items" v-loading="loading" empty-text="暂无日志" @row-click="openDetail">
        <el-table-column label="时间" width="168">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="模块" width="112">
          <template #default="{ row }">
            <el-tag effect="plain" :type="moduleTagType(row.module)">{{ row.module_label }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="级别" width="86" align="center">
          <template #default="{ row }">
            <el-tag :type="levelTagType(row.level)" effect="plain">{{ levelText(row.level) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="112">
          <template #default="{ row }">
            <el-tag :type="statusTagType(row.status)" effect="plain">{{ row.status_label || row.status || '-' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="事件" min-width="280" show-overflow-tooltip>
          <template #default="{ row }">
            <div class="event-title">{{ row.title }}</div>
            <div class="event-subtitle">{{ row.action_label }}</div>
          </template>
        </el-table-column>
        <el-table-column label="人类可读摘要" min-width="360" show-overflow-tooltip>
          <template #default="{ row }">{{ row.message || row.query || row.target || '-' }}</template>
        </el-table-column>
        <el-table-column label="对象/问题" min-width="260" show-overflow-tooltip>
          <template #default="{ row }">{{ row.query || row.target || '-' }}</template>
        </el-table-column>
        <el-table-column label="耗时" width="96" align="right">
          <template #default="{ row }">{{ formatDuration(row.duration_ms) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="86" fixed="right" align="center">
          <template #default="{ row }">
            <el-button type="primary" link @click.stop="openDetail(row)">详情</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无日志" />
        </template>
      </el-table>
      <el-pagination
        v-model:current-page="page"
        v-model:page-size="pageSize"
        layout="total, sizes, prev, pager, next, jumper"
        :total="total"
        :page-sizes="[20, 50, 100, 200]"
        @current-change="loadLogs"
        @size-change="handleSizeChange"
      />
    </div>

    <el-drawer v-model="detailVisible" direction="rtl" size="min(760px, 92vw)" :with-header="false">
      <template v-if="selectedLog">
        <div class="drawer-head">
          <div>
            <h2>{{ selectedLog.title }}</h2>
            <p>{{ formatTime(selectedLog.created_at) }} · {{ selectedLog.module_label }} · {{ selectedLog.action_label }}</p>
          </div>
          <el-button @click="detailVisible = false">收起</el-button>
        </div>
        <div class="detail-metrics">
          <span>级别 {{ levelText(selectedLog.level) }}</span>
          <span>状态 {{ selectedLog.status_label || selectedLog.status || '-' }}</span>
          <span>耗时 {{ formatDuration(selectedLog.duration_ms) }}</span>
          <span>ID {{ selectedLog.id }}</span>
        </div>
        <el-alert
          v-if="selectedLog.level === 'error'"
          type="error"
          show-icon
          :closable="false"
          :title="selectedLog.message || '操作失败'"
          class="detail-alert"
        />
        <dl class="detail-list">
          <div v-if="selectedLog.query">
            <dt>问题</dt>
            <dd>{{ selectedLog.query }}</dd>
          </div>
          <div v-if="selectedLog.target">
            <dt>对象</dt>
            <dd>{{ selectedLog.target }}</dd>
          </div>
          <div v-if="selectedLog.message">
            <dt>摘要</dt>
            <dd>{{ selectedLog.message }}</dd>
          </div>
        </dl>
        <el-collapse>
          <el-collapse-item title="结构化上下文">
            <pre>{{ formatJson(selectedLog.meta) }}</pre>
          </el-collapse-item>
          <el-collapse-item title="完整日志记录">
            <pre>{{ formatJson(selectedLog) }}</pre>
          </el-collapse-item>
        </el-collapse>
      </template>
    </el-drawer>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { Refresh, Search } from '@element-plus/icons-vue'
import { listAppLogs } from '../api/logs'

const items = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(50)
const loading = ref(false)
const timeRange = ref([])
const selectedLog = ref(null)
const detailVisible = ref(false)
const filters = reactive({
  keyword: '',
  module: '',
  level: '',
  status: ''
})

const currentCounts = computed(() => countBy(items.value, 'module'))
const currentLevelCounts = computed(() => countBy(items.value, 'level'))
const averageDuration = computed(() => {
  const durations = items.value.map((item) => item.duration_ms).filter((value) => Number.isFinite(value))
  if (!durations.length) return '-'
  const avg = durations.reduce((sum, value) => sum + value, 0) / durations.length
  return formatDuration(Math.round(avg))
})

function countBy(rows, field) {
  return rows.reduce((acc, item) => {
    const key = item[field] || 'unknown'
    acc[key] = (acc[key] || 0) + 1
    return acc
  }, {})
}

async function loadLogs() {
  loading.value = true
  try {
    const response = await listAppLogs(buildParams())
    items.value = response.items || []
    total.value = response.total || 0
  } finally {
    loading.value = false
  }
}

function buildParams() {
  const params = {
    limit: pageSize.value,
    offset: (page.value - 1) * pageSize.value
  }
  Object.entries(filters).forEach(([key, value]) => {
    if (value) params[key] = value
  })
  if (timeRange.value?.[0]) params.created_from = timeRange.value[0]
  if (timeRange.value?.[1]) params.created_to = timeRange.value[1]
  return params
}

function searchLogs() {
  page.value = 1
  loadLogs()
}

function handleSizeChange() {
  page.value = 1
  loadLogs()
}

function openDetail(row) {
  selectedLog.value = row
  detailVisible.value = true
}

function formatTime(value) {
  return value ? new Date(value).toLocaleString() : '-'
}

function formatDuration(value) {
  if (value === null || value === undefined) return '-'
  if (value < 1000) return `${value}ms`
  return `${(value / 1000).toFixed(1)}s`
}

function formatJson(value) {
  return JSON.stringify(value || {}, null, 2)
}

function levelText(level) {
  return { info: '普通', warning: '提醒', error: '错误' }[level] || level || '-'
}

function levelTagType(level) {
  return { info: 'info', warning: 'warning', error: 'danger' }[level] || 'info'
}

function moduleTagType(module) {
  return { chat: 'success', retrieval: 'primary', documents: 'warning' }[module] || 'info'
}

function statusTagType(status) {
  if (status === 'completed' || status === 'ok') return 'success'
  if (status === 'completed_with_errors' || status === 'running') return 'warning'
  if (status === 'failed') return 'danger'
  return 'info'
}

onMounted(loadLogs)
</script>

<style scoped>
.log-toolbar {
  align-items: flex-start;
}

.keyword-input {
  width: 360px;
}

.filter-select {
  width: 132px;
}

.time-range {
  width: 380px;
}

.log-summary {
  display: flex;
  flex-wrap: wrap;
  gap: var(--cacp-margin-space-s);
  margin-bottom: var(--cacp-margin-space-l);
}

.log-summary span,
.detail-metrics span {
  padding: var(--cacp-padding-space-xs) var(--cacp-padding-space-s);
  border-radius: var(--cacp-border-radius-base);
  background: var(--el-table-value-bg-color);
  color: var(--el-text-color-regular);
  font-size: 12px;
}

.table-panel {
  min-width: 0;
}

.event-title {
  color: var(--el-text-color-primary);
  font-weight: 600;
  line-height: 1.45;
}

.event-subtitle {
  margin-top: 2px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.drawer-head {
  display: flex;
  justify-content: space-between;
  gap: var(--cacp-margin-space-m);
  align-items: flex-start;
  padding-bottom: var(--cacp-padding-space-m);
  border-bottom: 1px solid var(--el-border-color-lighter);
}

.drawer-head h2 {
  margin: 0;
}

.drawer-head p {
  margin: 6px 0 0;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.detail-metrics {
  display: flex;
  flex-wrap: wrap;
  gap: var(--cacp-margin-space-s);
  margin: var(--cacp-margin-space-m) 0;
}

.detail-alert {
  margin-bottom: var(--cacp-margin-space-m);
}

.detail-list {
  display: grid;
  gap: var(--cacp-margin-space-s);
  margin: 0 0 var(--cacp-margin-space-m);
}

.detail-list div {
  min-width: 0;
  padding: var(--cacp-padding-space-s);
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--cacp-border-radius-base);
  background: var(--el-table-value-bg-color);
}

.detail-list dt {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.detail-list dd {
  margin: var(--cacp-margin-space-xs) 0 0;
  color: var(--el-text-color-primary);
  line-height: 1.65;
  word-break: break-word;
}

pre {
  max-height: 520px;
  overflow: auto;
  white-space: pre-wrap;
  word-break: break-word;
  line-height: 1.6;
}

@media (max-width: 900px) {
  .keyword-input,
  .filter-select,
  .time-range {
    width: 100%;
  }
}
</style>
