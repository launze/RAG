<template>
  <section>
    <h1 class="page-title">流程监控</h1>

    <div class="toolbar search-panel">
      <el-button :loading="loading" type="primary" @click="loadStatus">刷新状态</el-button>
      <el-button :loading="reindexingSearch" @click="runReindexSearch">重建 ES 索引</el-button>
      <el-button :loading="reindexingVectors" type="success" plain @click="runReindexVectors">重建向量库</el-button>
      <el-switch v-model="autoRefresh" active-text="自动刷新" />
      <span class="muted">最近刷新 {{ lastLoadedText }}</span>
    </div>

    <el-alert
      v-if="loadError"
      type="error"
      show-icon
      :closable="false"
      :title="loadError"
      class="monitor-alert"
    />

    <div class="overview-grid">
      <div class="panel metric-card">
        <small class="muted">服务</small>
        <strong>{{ monitor.service?.name || '-' }}</strong>
        <el-tag :type="statusType(monitor.service?.status)" effect="plain">{{ statusText(monitor.service?.status) }}</el-tag>
      </div>
      <div class="panel metric-card">
        <small class="muted">库内文档</small>
        <strong>{{ monitor.store?.documents ?? 0 }}</strong>
        <span class="muted">数据库 {{ monitor.database?.counts?.documents ?? 0 }}</span>
      </div>
      <div class="panel metric-card">
        <small class="muted">库内片段</small>
        <strong>{{ monitor.store?.segments ?? 0 }}</strong>
        <span class="muted">数据库 {{ monitor.database?.counts?.segments ?? 0 }}</span>
      </div>
      <div class="panel metric-card">
        <small class="muted">检索日志</small>
        <strong>{{ monitor.retrieval?.total ?? 0 }}</strong>
        <span class="muted">最近保留内存日志</span>
      </div>
    </div>

    <div class="monitor-grid">
      <div class="panel">
        <div class="section-head">
          <h2>核心组件</h2>
          <span class="muted">{{ monitor.time_ms ?? 0 }}ms</span>
        </div>
        <div class="component-list">
          <div class="component-row">
            <div>
              <strong>PostgreSQL</strong>
              <p>文档、片段、标签、入库记录</p>
            </div>
            <el-tag :type="statusType(monitor.database?.status)" effect="plain">{{ statusText(monitor.database?.status) }}</el-tag>
          </div>
          <div class="component-row">
            <div>
              <strong>Elasticsearch</strong>
              <p>{{ monitor.elasticsearch?.index || '-' }} · {{ monitor.elasticsearch?.document_count ?? 0 }} 条</p>
            </div>
            <el-tag :type="statusType(monitor.elasticsearch?.status)" effect="plain">
              {{ statusText(monitor.elasticsearch?.status) }}
            </el-tag>
          </div>
          <div class="component-row">
            <div>
              <strong>Weaviate</strong>
              <p>
                摘要 {{ monitor.weaviate?.classes?.GuanwenSegmentSummary?.count ?? 0 }} ·
                原文 {{ monitor.weaviate?.classes?.GuanwenSegmentText?.count ?? 0 }} ·
                覆盖率 {{ vectorCoverage }}%
              </p>
            </div>
            <el-tag :type="statusType(monitor.weaviate?.status)" effect="plain">{{ statusText(monitor.weaviate?.status) }}</el-tag>
          </div>
        </div>
      </div>

      <div class="panel">
        <div class="section-head">
          <h2>模型配置</h2>
        </div>
        <div class="kv-list">
          <span>大模型</span>
          <strong>{{ monitor.service?.llm_model || '-' }}</strong>
          <span>向量模型</span>
          <strong>{{ monitor.service?.embedding_model || '-' }}</strong>
          <span>重排模型</span>
          <strong>{{ monitor.service?.reranker_model || '-' }}</strong>
          <span>源目录</span>
          <strong>{{ monitor.service?.source_dir || '-' }}</strong>
        </div>
      </div>
    </div>

    <div class="panel vector-panel">
      <div class="section-head">
        <h2>索引覆盖</h2>
        <span class="muted">以数据库片段数 {{ dbSegmentCount }} 为基准</span>
      </div>
      <div class="coverage-grid">
        <div>
          <div class="coverage-head">
            <strong>Elasticsearch</strong>
            <span>{{ esCount }}/{{ dbSegmentCount }}</span>
          </div>
          <el-progress :percentage="esCoverage" :status="esCoverageStatus" />
        </div>
        <div>
          <div class="coverage-head">
            <strong>Weaviate 摘要向量</strong>
            <span>{{ summaryVectorCount }}/{{ dbSegmentCount }}</span>
          </div>
          <el-progress :percentage="summaryVectorCoverage" :status="summaryVectorCoverageStatus" />
        </div>
        <div>
          <div class="coverage-head">
            <strong>Weaviate 原文向量</strong>
            <span>{{ textVectorCount }}/{{ dbSegmentCount }}</span>
          </div>
          <el-progress :percentage="textVectorCoverage" :status="textVectorCoverageStatus" />
        </div>
      </div>
      <el-alert
        v-if="dbSegmentCount && (!summaryVectorCount || !textVectorCount)"
        type="warning"
        show-icon
        :closable="false"
        :title="vectorWarningText"
        class="monitor-alert inline-alert"
      />
      <pre v-if="lastReindexResult">{{ formatJson(lastReindexResult) }}</pre>
    </div>

    <div class="panel">
      <div class="section-head">
        <h2>文档入库流水线</h2>
        <el-tag :type="statusType(pipeline.status)" effect="plain">{{ statusText(pipeline.status || 'idle') }}</el-tag>
      </div>
      <div class="pipeline-grid">
        <div>
          <small class="muted">阶段</small>
          <strong>{{ pipeline.stage || '-' }}</strong>
        </div>
        <div>
          <small class="muted">文件进度</small>
          <strong>{{ pipeline.processed_files || 0 }}/{{ pipeline.total_files || 0 }}</strong>
        </div>
        <div>
          <small class="muted">本次文档</small>
          <strong>{{ pipeline.documents || 0 }}</strong>
        </div>
        <div>
          <small class="muted">本次片段</small>
          <strong>{{ pipeline.segments || 0 }}</strong>
        </div>
      </div>
      <el-progress
        :percentage="progress"
        :status="pipeline.status === 'completed' || pipeline.status === 'cleared' ? 'success' : undefined"
        class="progress"
      />
      <el-collapse>
        <el-collapse-item title="入库后索引结果">
          <pre>{{ formatJson({ elasticsearch: pipeline.elasticsearch, weaviate: pipeline.weaviate }) }}</pre>
        </el-collapse-item>
        <el-collapse-item title="流水线完整状态">
          <pre>{{ formatJson(pipeline) }}</pre>
        </el-collapse-item>
      </el-collapse>
      <el-table :data="pipeline.errors || []" empty-text="暂无数据" class="error-table">
        <el-table-column prop="path" label="文件" min-width="260" />
        <el-table-column prop="error" label="错误" min-width="320" />
        <template #empty>
          <el-empty description="暂无数据" />
        </template>
      </el-table>
    </div>

    <div class="monitor-grid">
      <div class="panel">
        <div class="section-head">
          <h2>最近入库记录</h2>
          <span class="muted">{{ monitor.database?.counts?.ingestion_runs ?? 0 }} 条</span>
        </div>
        <el-table :data="monitor.database?.recent_ingestion_runs || []" empty-text="暂无数据">
          <el-table-column prop="filename" label="文件" min-width="180" show-overflow-tooltip />
          <el-table-column label="状态" width="86" align="center">
            <template #default="{ row }">
              <el-tag :type="statusType(row.status)" size="small" effect="plain">{{ statusText(row.status) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="segment_count" label="片段" width="70" align="right" />
          <el-table-column label="耗时" width="90" align="right">
            <template #default="{ row }">{{ formatDuration(row.duration_ms) }}</template>
          </el-table-column>
          <el-table-column label="时间" width="170" align="center">
            <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
          </el-table-column>
          <template #empty>
            <el-empty description="暂无数据" />
          </template>
        </el-table>
      </div>

      <div class="panel">
        <div class="section-head">
          <h2>最近检索记录</h2>
          <span class="muted">{{ monitor.retrieval?.total ?? 0 }} 条</span>
        </div>
        <el-table :data="monitor.retrieval?.items || []" empty-text="暂无数据">
          <el-table-column prop="query" label="查询" min-width="180" show-overflow-tooltip />
          <el-table-column prop="total_candidates" label="候选" width="70" align="right" />
          <el-table-column prop="unique_candidates" label="去重" width="70" align="right" />
          <el-table-column label="耗时" width="90" align="right">
            <template #default="{ row }">{{ row.timing?.total_time_ms ?? 0 }}ms</template>
          </el-table-column>
          <el-table-column label="最终片段" min-width="120">
            <template #default="{ row }">{{ row.final_segment_ids?.join(', ') }}</template>
          </el-table-column>
          <template #empty>
            <el-empty description="暂无数据" />
          </template>
        </el-table>
      </div>
    </div>

    <div class="panel">
      <div class="section-head">
        <h2>完整监控 JSON</h2>
      </div>
      <pre>{{ formatJson(monitor) }}</pre>
    </div>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { reindexSearch, reindexVectors } from '../api/retrieval'
import { monitorStatus } from '../api/system'

const monitor = ref({})
const loading = ref(false)
const loadError = ref('')
const lastLoadedAt = ref(null)
const autoRefresh = ref(false)
const reindexingSearch = ref(false)
const reindexingVectors = ref(false)
const lastReindexResult = ref(null)
let timer = null

const pipeline = computed(() => monitor.value.store?.pipeline_status || {})
const dbSegmentCount = computed(() => monitor.value.database?.counts?.segments || monitor.value.store?.segments || 0)
const esCount = computed(() => monitor.value.elasticsearch?.document_count || 0)
const summaryVectorCount = computed(() => monitor.value.weaviate?.classes?.GuanwenSegmentSummary?.count || 0)
const textVectorCount = computed(() => monitor.value.weaviate?.classes?.GuanwenSegmentText?.count || 0)
const esCoverage = computed(() => coveragePercent(esCount.value))
const summaryVectorCoverage = computed(() => coveragePercent(summaryVectorCount.value))
const textVectorCoverage = computed(() => coveragePercent(textVectorCount.value))
const vectorCoverage = computed(() => Math.min(summaryVectorCoverage.value, textVectorCoverage.value))
const esCoverageStatus = computed(() => coverageStatus(esCoverage.value))
const summaryVectorCoverageStatus = computed(() => coverageStatus(summaryVectorCoverage.value))
const textVectorCoverageStatus = computed(() => coverageStatus(textVectorCoverage.value))
const vectorWarningText = computed(() => {
  if (summaryVectorCount.value && !textVectorCount.value) {
    return '摘要向量已有数据，但原文向量为 0。通常说明重建过程在摘要阶段后中断，或原文片段过长导致原文向量阶段失败。请重启后端后再次点击“重建向量库”。'
  }
  return '数据库已有片段，但 Weaviate 向量对象为 0。通常说明之前只从数据库加载了片段，尚未执行向量重建，或向量入库失败。'
})

const progress = computed(() => {
  const total = pipeline.value.total_files || 0
  if (!total) return ['completed', 'cleared'].includes(pipeline.value.status) ? 100 : 0
  return Math.min(100, Math.round(((pipeline.value.processed_files || 0) / total) * 100))
})

const lastLoadedText = computed(() => (lastLoadedAt.value ? lastLoadedAt.value.toLocaleTimeString() : '未刷新'))

async function loadStatus() {
  loading.value = true
  loadError.value = ''
  try {
    monitor.value = await monitorStatus()
    lastLoadedAt.value = new Date()
  } catch (error) {
    loadError.value = error?.response?.data?.detail || error.message || '加载监控状态失败'
  } finally {
    loading.value = false
  }
}

async function runReindexSearch() {
  reindexingSearch.value = true
  try {
    lastReindexResult.value = { elasticsearch: await reindexSearch() }
    await loadStatus()
    ElMessage.success('ES 索引重建完成')
  } finally {
    reindexingSearch.value = false
  }
}

async function runReindexVectors() {
  reindexingVectors.value = true
  try {
    lastReindexResult.value = { weaviate: await reindexVectors() }
    await loadStatus()
    ElMessage.success('向量库重建完成')
  } finally {
    reindexingVectors.value = false
  }
}

watch(autoRefresh, (enabled) => {
  if (timer) {
    clearInterval(timer)
    timer = null
  }
  if (enabled) {
    timer = setInterval(loadStatus, 5000)
  }
})

onMounted(loadStatus)
onBeforeUnmount(() => {
  if (timer) clearInterval(timer)
})

function statusText(status) {
  if (status === 'ok') return '正常'
  if (status === 'completed') return '已完成'
  if (status === 'cleared') return '已清理'
  if (status === 'running') return '运行中'
  if (status === 'failed') return '失败'
  if (status === 'disabled') return '未启用'
  if (status === 'idle') return '空闲'
  return status || '未知'
}

function statusType(status) {
  if (['ok', 'completed', 'cleared'].includes(status)) return 'success'
  if (status === 'running') return 'warning'
  if (status === 'failed') return 'danger'
  return 'info'
}

function coveragePercent(count) {
  if (!dbSegmentCount.value) return 0
  return Math.min(100, Math.round((count / dbSegmentCount.value) * 100))
}

function coverageStatus(percent) {
  if (percent >= 98) return 'success'
  if (percent === 0) return 'exception'
  return undefined
}

function formatDuration(value) {
  if (value === null || value === undefined) return '-'
  if (value < 1000) return `${value}ms`
  return `${(value / 1000).toFixed(1)}s`
}

function formatTime(value) {
  return value ? new Date(value).toLocaleString() : '-'
}

function formatJson(value) {
  return JSON.stringify(value || {}, null, 2)
}
</script>

<style scoped>
.monitor-alert {
  margin-bottom: var(--cacp-margin-space-l);
}

.inline-alert {
  margin: var(--cacp-margin-space-l) 0 0;
}

.overview-grid,
.monitor-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--cacp-margin-space-l);
  margin-bottom: var(--cacp-margin-space-l);
}

.monitor-grid {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.metric-card {
  display: grid;
  gap: var(--cacp-margin-space-s);
  min-height: 122px;
}

.metric-card strong {
  color: var(--el-text-color-primary);
  font-size: 24px;
  line-height: 1.2;
}

.section-head,
.component-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--cacp-margin-space-m);
}

.section-head {
  margin-bottom: var(--cacp-margin-space-m);
}

h2 {
  margin: 0;
}

.component-list {
  display: grid;
  gap: var(--cacp-margin-space-s);
}

.component-row {
  padding: var(--cacp-padding-space-m);
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--cacp-border-radius-base);
  background: var(--el-table-value-bg-color);
}

.component-row p {
  margin: var(--cacp-margin-space-xs) 0 0;
  color: var(--el-text-color-secondary);
}

.vector-panel {
  margin-bottom: var(--cacp-margin-space-l);
}

.coverage-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--cacp-margin-space-l);
}

.coverage-grid > div {
  padding: var(--cacp-padding-space-m);
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--cacp-border-radius-base);
  background: var(--el-table-value-bg-color);
}

.coverage-head {
  display: flex;
  justify-content: space-between;
  gap: var(--cacp-margin-space-m);
  margin-bottom: var(--cacp-margin-space-s);
}

.coverage-head span {
  color: var(--el-text-color-secondary);
  font-size: 13px;
}

.kv-list {
  display: grid;
  grid-template-columns: 96px minmax(0, 1fr);
  gap: var(--cacp-margin-space-l) var(--cacp-margin-space-m);
}

.kv-list span {
  color: var(--el-text-color-secondary);
}

.kv-list strong {
  min-width: 0;
  word-break: break-word;
}

.pipeline-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--cacp-margin-space-m);
}

.pipeline-grid div {
  padding: var(--cacp-padding-space-m);
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--cacp-border-radius-base);
  background: var(--el-table-value-bg-color);
}

.pipeline-grid small,
.pipeline-grid strong {
  display: block;
}

.pipeline-grid strong {
  margin-top: var(--cacp-margin-space-s);
  font-size: 21px;
}

.progress {
  margin: var(--cacp-margin-space-l) 0;
}

.error-table {
  margin-top: var(--cacp-margin-space-l);
}

pre {
  max-height: 440px;
  overflow: auto;
  color: var(--el-text-color-regular);
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-word;
}

@media (max-width: 1280px) {
  .overview-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .monitor-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 720px) {
  .overview-grid,
  .pipeline-grid,
  .coverage-grid {
    grid-template-columns: 1fr;
  }
}
</style>
