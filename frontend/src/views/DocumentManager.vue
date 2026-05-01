<template>
  <section>

    <div class="panel stats">
      <span>库内文档 {{ stats.total ?? 0 }}</span>
      <span>父段 {{ stats.parent_segments ?? 0 }}</span>
      <span>库内片段 {{ stats.segments ?? 0 }}</span>
      <span>已完成 {{ stats.completed ?? 0 }}</span>
      <div class="control-group">
        <small class="muted">文件筛选</small>
        <el-select v-model="ingestionStatusFilter" class="status-filter" @change="handleFilterChange">
          <el-option label="未入库" value="pending" />
          <el-option label="已入库" value="completed" />
          <el-option label="失败" value="failed" />
          <el-option label="全部" value="all" />
        </el-select>
      </div>
      <div class="control-group model-control">
        <small class="muted">入库模型</small>
        <el-select v-model="ingestModelId" placeholder="默认 LLM" clearable filterable>
          <el-option label="默认 LLM" value="" />
          <el-option
            v-for="model in modelOptions"
            :key="model.id"
            :label="model.label"
            :value="model.id"
          />
        </el-select>
      </div>
      <div class="control-group">
        <small class="muted">并发数</small>
        <el-input-number v-model="llmConcurrency" :min="1" :max="20" />
      </div>
      <el-button type="warning" :loading="initializing" @click="initializeDirectory">初始化目录</el-button>
      <el-button type="success" :loading="batchIngesting" :disabled="!selectedCount" @click="runBatchIngest">
        批量入库选中 {{ selectedCount }}
      </el-button>
      <el-upload
        :show-file-list="false"
        :auto-upload="false"
        accept=".md,.txt,.docx,.xlsx"
        :on-change="handleUploadChange"
      >
        <el-button :loading="uploading" type="primary">上传并入库</el-button>
      </el-upload>
    </div>

    <div v-if="ingestProgressVisible" class="panel ingest-progress">
      <div class="progress-head">
        <div>
          <h2>入库进度</h2>
          <p>{{ liveStatus.current_operation || liveStatus.stage || '等待开始' }}</p>
        </div>
        <el-tag :type="statusType(liveStatus.status)" effect="plain">{{ statusText(liveStatus.status) }}</el-tag>
      </div>
      <el-progress :percentage="ingestProgress" :status="progressStatus(liveStatus.status)" />
      <div class="progress-grid">
        <div>
          <small class="muted">文件进度</small>
          <strong>{{ liveStatus.processed_files || 0 }}/{{ liveStatus.total_files || 0 }}</strong>
        </div>
        <div>
          <small class="muted">当前文件</small>
          <strong>{{ liveStatus.current_file || '-' }}</strong>
        </div>
        <div>
          <small class="muted">大模型批次</small>
          <strong>{{ liveStatus.current_batch || 0 }}/{{ liveStatus.total_batches || 0 }}</strong>
        </div>
        <div>
          <small class="muted">句子范围</small>
          <strong>{{ formatSentenceRange(liveStatus.current_batch_sentence_range) }}</strong>
        </div>
      </div>
      <div v-if="liveSseBatches.length" class="sse-grid">
        <div v-for="batch in liveSseBatches" :key="batch.batch_index" class="sse-card">
          <div class="sse-card-head">
            <strong>批次 {{ batch.batch_index }}/{{ batch.total_batches || liveStatus.total_batches || 0 }}</strong>
            <el-tag size="small" :type="batchStatusType(batch.status)" effect="plain">
              {{ batchStatusText(batch.status) }}
            </el-tag>
          </div>
          <div class="sse-meta">
            <span>句子 {{ formatSentenceRange(batch.sentence_range) }}</span>
            <span>首包 {{ formatDuration(batch.first_chunk_ms) }}</span>
            <span>耗时 {{ formatDuration(batch.elapsed_ms) }}</span>
            <span>chunk {{ batch.chunk_count || 0 }}</span>
            <span>字符 {{ batch.received_chars || 0 }}</span>
          </div>
          <pre>{{ batch.preview || batch.error || '等待模型返回' }}</pre>
        </div>
      </div>
      <el-alert
        v-if="liveStatus.errors?.length"
        type="warning"
        show-icon
        :closable="false"
        :title="`已有 ${liveStatus.errors.length} 个错误，可点击文件行查看入库过程详情`"
        class="progress-alert"
      />
    </div>

    <div class="workbench">
      <div class="panel file-panel">
        <div class="table-head">
          <h2>当前目录文件</h2>
          <div class="table-actions">
            <span class="selection-summary">已选 {{ selectedCount }} / 筛选 {{ fileTotal }}</span>
            <el-button :disabled="!selectedPath" @click="detailDrawerVisible = true">查看当前过程</el-button>
            <el-button :loading="selectingAll" @click="selectAllFiltered">选择全部筛选结果</el-button>
            <el-button :disabled="!selectedCount" @click="clearSelection">清空选择</el-button>
            <el-button :loading="loading" @click="loadData">刷新</el-button>
          </div>
        </div>
        <el-table
          ref="fileTableRef"
          :data="files"
          row-key="relative_path"
          empty-text="暂无数据"
          :row-class-name="fileRowClassName"
          @selection-change="handleSelectionChange"
          @row-click="showIngestionRun"
        >
          <el-table-column type="selection" width="48" reserve-selection />
          <el-table-column prop="filename" label="文件名" min-width="360" show-overflow-tooltip />
          <el-table-column label="入库过程" min-width="260">
            <template #default="{ row }">
              <div class="ingestion-cell">
                <el-tag :type="statusType(row.ingestion?.status)" effect="plain">
                  {{ statusText(row.ingestion?.status) }}
                </el-tag>
                <span v-if="row.ingestion" class="muted">
                  {{ row.ingestion.segment_count }} 段 / {{ formatDuration(row.ingestion.duration_ms) }}
                </span>
                <span v-else class="muted">暂无数据库记录</span>
              </div>
              <div v-if="row.ingestion" class="run-meta">
                {{ formatTime(row.ingestion.created_at) }} · {{ previewText(row.ingestion.model || '未记录模型', 36) }}
              </div>
              <div v-if="row.ingestion?.error_message" class="error-inline">
                <span>{{ previewText(row.ingestion.error_message, tableTextLimit) }}</span>
                <el-button
                  v-if="isLongText(row.ingestion.error_message, tableTextLimit)"
                  type="primary"
                  link
                  @click.stop="showIngestionRun(row)"
                >
                  查看全文
                </el-button>
              </div>
            </template>
          </el-table-column>
          <el-table-column prop="size" label="大小" width="110" align="right" />
          <el-table-column label="操作" width="210" fixed="right" align="center">
            <template #default="{ row }">
              <el-button type="text" @click.stop="showIngestionRun(row)">查看过程</el-button>
              <el-button
                type="text"
                :loading="singlePath === row.relative_path"
                @click.stop="runSingleIngest(row)"
              >
                单个入库
              </el-button>
            </template>
          </el-table-column>
          <template #empty>
            <el-empty description="暂无数据" />
          </template>
        </el-table>
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          layout="total, sizes, prev, pager, next, jumper"
          :total="fileTotal"
          :page-sizes="[10, 20, 50, 100]"
          class="pager"
          @current-change="loadFiles"
          @size-change="handleSizeChange"
        />
      </div>
    </div>

    <el-drawer
      v-model="detailDrawerVisible"
      direction="rtl"
      size="min(720px, 92vw)"
      class="ingestion-drawer"
      :with-header="false"
      :close-on-click-modal="true"
    >
      <div class="drawer-head">
        <div>
          <h2>入库过程详情</h2>
          <p>{{ selectedRun?.filename || selectedFileName || '未选择文件' }}</p>
        </div>
        <div class="drawer-actions">
          <el-tag v-if="selectedRun" :type="statusType(selectedRun.status)" effect="plain">
            {{ statusText(selectedRun.status) }}
          </el-tag>
          <el-button @click="detailDrawerVisible = false">收起</el-button>
        </div>
      </div>
      <el-empty v-if="!selectedPath && !selectedRunLoading" description="请选择文件查看入库过程" />
      <el-skeleton v-else-if="selectedRunLoading" :rows="8" animated />
      <el-empty v-else-if="!selectedRun" description="该文件暂无入库过程记录" />
      <template v-else>
        <div class="trace-metrics">
          <span>文件 {{ selectedRun.filename }}</span>
          <span>模型 {{ selectedRun.model || '未记录' }}</span>
          <span>耗时 {{ formatDuration(selectedRun.duration_ms) }}</span>
          <span>片段 {{ selectedRun.segment_count }}</span>
          <span>时间 {{ formatTime(selectedRun.created_at) }}</span>
        </div>
        <el-alert
          v-if="selectedRun.error_message"
          type="error"
          show-icon
          :closable="false"
          :title="selectedRun.error_message"
          class="trace-alert"
        />
        <el-collapse v-if="selectedTrace" accordion>
          <el-collapse-item v-if="selectedTrace.error || selectedTrace.error_type" title="失败诊断">
            <div class="trace-metrics">
              <span>类型 {{ selectedTrace.error_type || '未知' }}</span>
              <span>操作 {{ selectedTrace.current_operation || '未知' }}</span>
              <span>批次 {{ selectedTrace.current_batch || 0 }}/{{ selectedTrace.total_batches || 0 }}</span>
              <span>句子 {{ formatSentenceRange(selectedTrace.current_batch_sentence_range) }}</span>
            </div>
            <h3>错误信息</h3>
            <pre>{{ selectedTrace.error || selectedRun.error_message || '旧记录未保存错误信息' }}</pre>
            <h3 v-if="selectedTrace.error_repr">异常 repr</h3>
            <pre v-if="selectedTrace.error_repr">{{ selectedTrace.error_repr }}</pre>
            <h3 v-if="selectedTrace.traceback">Traceback</h3>
            <pre v-if="selectedTrace.traceback">{{ selectedTrace.traceback }}</pre>
          </el-collapse-item>
          <el-collapse-item title="句子编号预览">
            <pre>{{ formatJson(selectedTrace.numbered_sentences_preview) }}</pre>
          </el-collapse-item>
          <el-collapse-item
            v-for="batch in selectedTrace.batches || []"
            :key="batch.batch_index"
            :title="`大模型批次 ${batch.batch_index}`"
          >
            <div class="trace-metrics">
              <span>状态 {{ batch.status || 'ok' }}</span>
              <span>模型 {{ batch.model || '未调用或已回退' }}</span>
              <span>句子 {{ batch.sentence_range?.join(' - ') }}</span>
              <span>耗时 {{ formatDuration(batch.duration_ms) }}</span>
              <span>片段 {{ batch.segment_count }}</span>
            </div>
            <h3 v-if="batch.coverage">覆盖情况</h3>
            <pre v-if="batch.coverage">{{ formatJson(batch.coverage) }}</pre>
            <h3 v-if="batch.stream">SSE 流式统计</h3>
            <pre v-if="batch.stream">{{ formatJson(batch.stream) }}</pre>
            <h3 v-if="batch.errors?.length">批次错误</h3>
            <pre v-if="batch.errors?.length">{{ formatJson(batch.errors) }}</pre>
            <h3>System Prompt</h3>
            <pre>{{ batch.system_prompt }}</pre>
            <h3>原始输入</h3>
            <pre>{{ batch.user_prompt }}</pre>
            <h3>原始返回</h3>
            <pre>{{ batch.raw_response }}</pre>
            <h3>解析 JSON</h3>
            <pre>{{ formatJson(batch.parsed_response) }}</pre>
          </el-collapse-item>
          <el-collapse-item title="最终分段内容">
            <div
              v-for="segment in selectedTrace.final_segments || []"
              :key="segment.segment_id || segment.segment_index"
              class="segment-block"
            >
              <strong>#{{ segment.segment_index }} {{ segment.article_no || '' }}</strong>
              <p v-if="segment.parent_title" class="muted">父段：{{ segment.parent_title }}</p>
              <p>{{ segment.summary }}</p>
              <div class="badges">
                <el-tag v-for="keyword in segment.keywords || []" :key="keyword" size="small" effect="plain">
                  {{ keyword }}
                </el-tag>
                <el-tag
                  v-for="tag in segment.tags || []"
                  :key="tag.id"
                  size="small"
                  type="success"
                  effect="plain"
                >
                  标签 {{ tag.id }}{{ tag.confidence ? ` / ${tag.confidence}` : '' }}
                </el-tag>
              </div>
              <pre>{{ segment.original_text }}</pre>
            </div>
          </el-collapse-item>
          <el-collapse-item title="完整持久化 JSON">
            <pre>{{ formatJson(selectedRun) }}</pre>
          </el-collapse-item>
        </el-collapse>
      </template>
    </el-drawer>
  </section>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  documentStats,
  initializeSourceFiles,
  listSourceFiles,
  listSourceFilePaths,
  llmIngestSelected,
  llmIngestFile,
  pipelineStatus,
  sourceFileIngestionRun,
  uploadIngest
} from '../api/documents'
import { listChatModels as fetchChatModels } from '../api/chat'

const files = ref([])
const fileTotal = ref(0)
const page = ref(1)
const pageSize = ref(20)
const stats = ref({})
const loading = ref(false)
const initializing = ref(false)
const batchIngesting = ref(false)
const uploading = ref(false)
const singlePath = ref('')
const ingestModelId = ref('')
const llmConcurrency = ref(1)
const ingestionStatusFilter = ref('pending')
const fileTableRef = ref(null)
const selectedRelativePaths = ref([])
const selectingAll = ref(false)
const modelOptions = ref([])
const runTrace = ref(null)
const liveStatus = ref({})
const selectedPath = ref('')
const selectedFileName = ref('')
const selectedRun = ref(null)
const selectedRunLoading = ref(false)
const detailDrawerVisible = ref(false)
const tableTextLimit = 72
const selectedTrace = computed(() => selectedRun.value?.trace || null)
const selectedCount = computed(() => selectedRelativePaths.value.length)
const ingestProgressVisible = computed(
  () => batchIngesting.value || uploading.value || singlePath.value || liveStatus.value.status === 'running'
)
const ingestProgress = computed(() => {
  const total = liveStatus.value.total_files || 0
  if (!total) return ['completed', 'completed_with_errors'].includes(liveStatus.value.status) ? 100 : 0
  return Math.min(100, Math.round(((liveStatus.value.processed_files || 0) / total) * 100))
})
const liveSseBatches = computed(() => liveStatus.value.llm_sse_batches || [])
let progressTimer = null
let suppressSelectionChange = false

async function loadFiles() {
  const response = await listSourceFiles({
    limit: pageSize.value,
    offset: (page.value - 1) * pageSize.value,
    ingestion_status: ingestionStatusFilter.value
  })
  files.value = response.items
  fileTotal.value = response.total
  await restoreCurrentPageSelection()
}

async function loadData() {
  loading.value = true
  try {
    const [statData] = await Promise.all([documentStats(), loadFiles(), loadModelOptions()])
    stats.value = statData
  } finally {
    loading.value = false
  }
}

async function loadModelOptions() {
  if (modelOptions.value.length) return modelOptions.value
  modelOptions.value = await fetchChatModels()
  return modelOptions.value
}

function ingestParams(extra = {}) {
  return {
    index_vectors: true,
    llm_concurrency: llmConcurrency.value,
    ...(ingestModelId.value ? { model_id: ingestModelId.value } : {}),
    ...extra
  }
}

async function initializeDirectory() {
  await ElMessageBox.confirm(
    '将删除所有已入库文档、父子分段、标签绑定、入库记录、ES 索引和向量库内容，然后重新读取当前源目录文件。源文件不会删除，完成后文件会回到未入库等待选择。',
    '初始化目录',
    { type: 'warning' }
  )
  initializing.value = true
  try {
    runTrace.value = await initializeSourceFiles()
    liveStatus.value = runTrace.value
    selectedRun.value = null
    selectedPath.value = ''
    ingestionStatusFilter.value = 'pending'
    page.value = 1
    clearSelection()
    await loadData()
    ElMessage.success(`初始化完成，读取到 ${runTrace.value.total_files || 0} 个源文件`)
  } catch (error) {
    ElMessage.error(formatRequestError(error, '初始化目录失败'))
  } finally {
    initializing.value = false
  }
}

async function runBatchIngest() {
  if (!selectedRelativePaths.value.length) {
    ElMessage.warning('请先选择要入库的文件')
    return
  }
  batchIngesting.value = true
  startProgressPolling()
  try {
    runTrace.value = await llmIngestSelected(selectedRelativePaths.value, ingestParams())
    liveStatus.value = runTrace.value
    await loadData()
    if (selectedPath.value) {
      await fetchSelectedRun(selectedPath.value)
    }
    notifyIngestResult(runTrace.value, '批处理入库完成', '批处理入库失败')
  } catch (error) {
    ElMessage.error(formatRequestError(error, '批处理入库失败'))
  } finally {
    batchIngesting.value = false
    await refreshProgress()
    stopProgressPolling()
  }
}

async function runSingleIngest(row) {
  singlePath.value = row.relative_path
  startProgressPolling()
  try {
    runTrace.value = await llmIngestFile(row.relative_path, ingestParams())
    liveStatus.value = runTrace.value
    await loadData()
    await showIngestionRun(row)
    notifyIngestResult(runTrace.value, '单个文件入库完成', '单个文件入库失败')
  } catch (error) {
    ElMessage.error(formatRequestError(error, '单个文件入库失败'))
  } finally {
    singlePath.value = ''
    await refreshProgress()
    stopProgressPolling()
  }
}

async function handleUploadChange(uploadFile) {
  const file = uploadFile.raw
  if (!file) return
  const suffix = file.name.slice(file.name.lastIndexOf('.')).toLowerCase()
  if (!['.md', '.txt', '.docx', '.xlsx'].includes(suffix)) {
    ElMessage.error('只支持 md、txt、docx、xlsx')
    return
  }
  uploading.value = true
  startProgressPolling()
  try {
    runTrace.value = await uploadIngest(file, ingestParams())
    liveStatus.value = runTrace.value
    await loadData()
    notifyIngestResult(runTrace.value, '上传文件入库完成', '上传文件入库失败')
  } catch (error) {
    ElMessage.error(formatRequestError(error, '上传文件入库失败'))
  } finally {
    uploading.value = false
    await refreshProgress()
    stopProgressPolling()
  }
}

function startProgressPolling() {
  stopProgressPolling()
  refreshProgress()
  progressTimer = setInterval(refreshProgress, 2000)
}

function stopProgressPolling() {
  if (progressTimer) {
    clearInterval(progressTimer)
    progressTimer = null
  }
}

async function refreshProgress() {
  try {
    liveStatus.value = await pipelineStatus()
  } catch {
    // Keep the last known progress visible; the main request will surface final errors.
  }
}

async function showIngestionRun(row) {
  selectedPath.value = row.relative_path
  selectedFileName.value = row.filename
  detailDrawerVisible.value = true
  await fetchSelectedRun(row.relative_path)
}

async function fetchSelectedRun(relativePath) {
  selectedRunLoading.value = true
  try {
    const response = await sourceFileIngestionRun(relativePath)
    selectedRun.value = response.run
  } finally {
    selectedRunLoading.value = false
  }
}

function handleSizeChange() {
  page.value = 1
  loadFiles()
}

async function handleFilterChange() {
  page.value = 1
  clearSelection()
  await loadFiles()
}

function handleSelectionChange(rows) {
  if (suppressSelectionChange) return
  const currentPagePaths = new Set(files.value.map((file) => file.relative_path))
  const selectedOnPage = rows.map((row) => row.relative_path)
  const retained = selectedRelativePaths.value.filter((path) => !currentPagePaths.has(path))
  selectedRelativePaths.value = Array.from(new Set([...retained, ...selectedOnPage]))
}

async function selectAllFiltered() {
  selectingAll.value = true
  try {
    const response = await listSourceFilePaths({ ingestion_status: ingestionStatusFilter.value })
    selectedRelativePaths.value = response.relative_paths || []
    await restoreCurrentPageSelection()
    ElMessage.success(`已选择 ${selectedRelativePaths.value.length} 个文件`)
  } catch (error) {
    ElMessage.error(formatRequestError(error, '选择全部筛选结果失败'))
  } finally {
    selectingAll.value = false
  }
}

function clearSelection() {
  selectedRelativePaths.value = []
  fileTableRef.value?.clearSelection()
}

async function restoreCurrentPageSelection() {
  await nextTick()
  const table = fileTableRef.value
  if (!table) return
  suppressSelectionChange = true
  table.clearSelection()
  const selected = new Set(selectedRelativePaths.value)
  files.value.forEach((row) => {
    if (selected.has(row.relative_path)) {
      table.toggleRowSelection(row, true)
    }
  })
  await nextTick()
  suppressSelectionChange = false
}

function fileRowClassName({ row }) {
  return row.relative_path === selectedPath.value ? 'selected-file-row' : ''
}

function statusText(status) {
  if (status === 'completed') return '已入库'
  if (status === 'completed_with_errors') return '部分完成'
  if (status === 'failed') return '失败'
  if (status === 'running') return '处理中'
  return '未入库'
}

function statusType(status) {
  if (status === 'completed') return 'success'
  if (status === 'completed_with_errors') return 'warning'
  if (status === 'failed') return 'danger'
  if (status === 'running') return 'warning'
  return 'info'
}

function batchStatusText(status) {
  if (status === 'starting') return '等待首包'
  if (status === 'streaming') return '流式返回'
  if (status === 'ok') return '完成'
  if (status === 'retrying') return '重试中'
  if (status === 'fallback') return '本地回退'
  if (status === 'failed') return '失败'
  return status || '等待'
}

function batchStatusType(status) {
  if (status === 'ok') return 'success'
  if (status === 'retrying' || status === 'fallback') return 'warning'
  if (status === 'failed') return 'danger'
  if (status === 'streaming') return 'primary'
  return 'info'
}

function progressStatus(status) {
  if (status === 'completed') return 'success'
  if (status === 'completed_with_errors') return 'warning'
  if (status === 'failed') return 'exception'
  return undefined
}

function formatDuration(value) {
  if (value === null || value === undefined) return '未记录'
  if (value < 1000) return `${value}ms`
  return `${(value / 1000).toFixed(1)}s`
}

function formatTime(value) {
  if (!value) return '未记录'
  return new Date(value).toLocaleString()
}

function formatSentenceRange(value) {
  return Array.isArray(value) && value.length === 2 ? `${value[0]} - ${value[1]}` : '-'
}

function formatJson(value) {
  return JSON.stringify(value || {}, null, 2)
}

function normalizeInlineText(value) {
  return String(value || '').replace(/\s+/g, ' ').trim()
}

function previewText(value, limit) {
  const text = normalizeInlineText(value)
  return text.length > limit ? `${text.slice(0, limit)}...` : text
}

function isLongText(value, limit) {
  return normalizeInlineText(value).length > limit
}

function notifyIngestResult(result, successMessage, failureMessage) {
  if (result?.status === 'failed') {
    ElMessage.error(pipelineErrorMessage(result, failureMessage))
    return
  }
  if (result?.status === 'completed_with_errors') {
    ElMessage.warning(pipelineErrorMessage(result, `${successMessage}，但部分文件失败`))
    return
  }
  ElMessage.success(successMessage)
}

function pipelineErrorMessage(result, fallback) {
  const errors = result?.errors || []
  const latest = errors[errors.length - 1]
  const message = latest?.message || latest?.error || result?.debug_trace?.error
  return message ? `${fallback}：${message}` : fallback
}

function formatRequestError(error, fallback) {
  const detail = error?.response?.data?.detail
  if (Array.isArray(detail)) {
    return `${fallback}：${detail.map((item) => item.msg || JSON.stringify(item)).join('；')}`
  }
  return detail ? `${fallback}：${detail}` : error?.message ? `${fallback}：${error.message}` : fallback
}

onMounted(loadData)
onBeforeUnmount(stopProgressPolling)
</script>

<style scoped>
.stats,
.table-head,
.drawer-head,
.drawer-actions,
.trace-metrics,
.ingestion-cell,
.badges {
  display: flex;
  align-items: center;
  gap: var(--cacp-margin-space-m);
  flex-wrap: wrap;
}

.stats,
.panel {
  margin-bottom: var(--cacp-margin-space-l);
}

.stats {
  padding: var(--cacp-padding-space-m) var(--cacp-padding-space-l);
  justify-content: space-between;
}

.stats > span {
  font-size: 13px;
}

.control-group {
  display: flex;
  align-items: center;
  gap: var(--cacp-margin-space-s);
}

.model-control {
  min-width: 260px;
}

.model-control .el-select {
  width: 190px;
}

.status-filter {
  width: 110px;
}

.table-actions {
  display: flex;
  align-items: center;
  gap: var(--cacp-margin-space-s);
  flex-wrap: wrap;
  justify-content: flex-end;
}

.selection-summary {
  color: var(--el-text-color-secondary);
  font-size: 13px;
}

.workbench {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--cacp-margin-space-l);
  align-items: start;
}

.ingest-progress {
  display: grid;
  gap: 14px;
}

.progress-head {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: flex-start;
}

.progress-head p {
  margin: 6px 0 0;
  color: var(--el-text-color-secondary);
}

.progress-grid {
  display: grid;
  grid-template-columns: 120px minmax(0, 1fr) 120px 120px;
  gap: 12px;
}

.progress-grid div {
  min-width: 0;
  padding: 12px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  background: #fbfcfd;
}

.progress-grid small,
.progress-grid strong {
  display: block;
}

.progress-grid strong {
  margin-top: 6px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.progress-alert {
  margin-top: 2px;
}

.sse-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 12px;
}

.sse-card {
  min-width: 0;
  padding: 12px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  background: #fbfcfd;
}

.sse-card-head {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  align-items: center;
}

.sse-card-head strong {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.sse-meta {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
  margin-top: 8px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.sse-card pre {
  height: 112px;
  margin: 10px 0 0;
  padding: 8px;
  overflow: auto;
  border-radius: 6px;
  background: #f4f6f8;
  color: var(--el-text-color-regular);
  line-height: 1.5;
  white-space: pre-wrap;
  word-break: break-word;
}

.file-panel {
  min-width: 0;
}

.table-head {
  justify-content: space-between;
  margin-bottom: var(--cacp-margin-space-m);
}

.drawer-head {
  justify-content: space-between;
  margin-bottom: var(--cacp-margin-space-m);
  padding-bottom: var(--cacp-padding-space-m);
  border-bottom: 1px solid var(--el-border-color-lighter);
  align-items: flex-start;
}

.drawer-head p {
  max-width: 460px;
  margin: 6px 0 0;
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.5;
  word-break: break-all;
}

.drawer-actions {
  gap: var(--cacp-margin-space-s);
  justify-content: flex-end;
}

.ingestion-cell {
  gap: var(--cacp-margin-space-s);
}

.run-meta {
  margin-top: var(--cacp-margin-space-xs);
  color: var(--el-text-color-secondary);
  font-size: 12px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.error-inline {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin-top: 4px;
  color: var(--el-color-danger);
  font-size: 12px;
  line-height: 1.45;
}

.error-inline span {
  min-width: 0;
  flex: 1;
  display: -webkit-box;
  overflow: hidden;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  word-break: break-all;
}

.error-inline .el-button {
  flex: 0 0 auto;
  height: auto;
  padding: 0;
  font-size: 12px;
}

h2 {
  margin: 0;
}

h3 {
  margin: var(--cacp-margin-space-l) 0 var(--cacp-margin-space-s);
}

.pager {
  margin-top: var(--cacp-margin-space-l);
}

:deep(.ingestion-drawer .el-drawer__body) {
  padding: var(--cacp-padding-space-l);
}

:deep(.ingestion-drawer pre) {
  max-height: 360px;
  overflow: auto;
  white-space: pre-wrap;
  line-height: 1.6;
  word-break: break-word;
}

.trace-metrics span {
  font-size: 12px;
}

.trace-alert {
  margin: var(--cacp-margin-space-m) 0;
}

.segment-block {
  padding: var(--cacp-padding-space-m) 0;
  border-top: 1px solid var(--el-border-color-lighter);
}

.segment-block p {
  margin: var(--cacp-margin-space-s) 0;
  color: var(--el-text-color-regular);
  line-height: 1.65;
}

:deep(.selected-file-row td) {
  background: var(--el-table-check-bg);
}

@media (max-width: 1280px) {
  .progress-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 720px) {
  .progress-grid {
    grid-template-columns: 1fr;
  }

  .drawer-head,
  .drawer-actions {
    align-items: stretch;
  }

  .drawer-actions {
    width: 100%;
  }
}
</style>
