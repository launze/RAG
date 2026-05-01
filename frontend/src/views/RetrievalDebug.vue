<template>
  <section>
    <h1 class="page-title">检索调试</h1>
    <div class="toolbar search-panel">
      <el-input v-model="query" placeholder="输入问题或关键词" @keyup.enter="runSearch" />
      <el-select v-model="queryUnderstandingMode" class="mode-select">
        <el-option label="快速调试" value="local" />
        <el-option label="LLM理解" value="llm" />
      </el-select>
      <el-select v-model="validityFilter" class="filter-select">
        <el-option label="现行有效" value="现行有效" />
        <el-option label="历史版本" value="历史版本" />
        <el-option label="全部" value="全部" />
      </el-select>
      <el-input-number v-model="topK" :min="1" :max="20" controls-position="right" class="number-input" />
      <span class="field-hint">结果数</span>
      <el-input-number
        v-model="maxCandidates"
        :min="8"
        :max="80"
        controls-position="right"
        class="number-input"
      />
      <span class="field-hint">重排候选</span>
      <el-button type="primary" :loading="loading" @click="runSearch">搜索</el-button>
    </div>

    <el-alert
      v-if="errorMessage"
      type="error"
      show-icon
      :closable="true"
      :title="errorMessage"
      class="retrieval-alert"
      @close="errorMessage = ''"
    />

    <div class="path-grid" v-if="data">
      <PathResultCard title="标签摘要向量" path-name="tag_summary_vector" :result="data?.path_details?.tag_summary_vector" />
      <PathResultCard title="摘要混合召回" path-name="summary_hybrid" :result="data?.path_details?.summary_hybrid" />
      <PathResultCard title="原文混合召回" path-name="text_hybrid" :result="data?.path_details?.text_hybrid" />
    </div>

    <div class="panel metrics" v-if="data">
      <span>去重前 {{ data.total_candidates }} 条</span>
      <span>去重后 {{ data.unique_candidates }} 条</span>
      <span>策略 {{ data.candidate_strategy }}</span>
      <span>总耗时 {{ data.timing.total_time_ms }}ms</span>
      <span>查询理解 {{ data.timing.query_understanding_time_ms ?? 0 }}ms</span>
      <span>向量化 {{ data.timing.embedding_time_ms ?? 0 }}ms</span>
      <span>三路召回 {{ data.timing.path_search_time_ms ?? 0 }}ms</span>
      <span>重排 {{ data.timing.rerank_time_ms ?? 0 }}ms</span>
      <span>合并 {{ data.timing.merge_time_ms ?? 0 }}ms</span>
    </div>

    <div class="panel debug-panel" v-if="data?.debug_trace">
      <h2>透明调试</h2>
      <el-collapse>
        <el-collapse-item title="查询理解 JSON">
          <pre>{{ formatJson(data.debug_trace.query_understanding) }}</pre>
        </el-collapse-item>
        <el-collapse-item title="分路召回日志">
          <div v-for="(pathTrace, pathName) in data.debug_trace.paths" :key="pathName" class="trace-block">
            <strong>{{ pathName }}</strong>
            <pre>{{ formatJson(pathTrace) }}</pre>
          </div>
        </el-collapse-item>
        <el-collapse-item title="候选合并">
          <pre>{{ formatJson(data.debug_trace.merge) }}</pre>
        </el-collapse-item>
        <el-collapse-item title="重排输入与输出">
          <pre>{{ formatJson(data.debug_trace.rerank) }}</pre>
        </el-collapse-item>
        <el-collapse-item title="完整 Trace">
          <pre>{{ formatJson(data.debug_trace) }}</pre>
        </el-collapse-item>
      </el-collapse>
    </div>

    <div class="panel">
      <h2>重排序结果</h2>
      <el-empty v-if="!data" description="输入查询后点击搜索开始调试" />
      <el-empty v-else-if="!data.final_segments?.length" description="暂无检索结果" />
      <div v-for="item in data?.final_segments || []" :key="item.segment_id" class="final-item">
        <div class="final-head">
          <strong>{{ item.title || item.filename }}</strong>
          <el-tag type="success">{{ item.score }}</el-tag>
        </div>
        <div class="badges">
          <el-tag v-for="path in item.source_paths" :key="path" size="small" effect="plain">{{ path }}</el-tag>
          <el-tag v-if="item.article_no" size="small" type="warning" effect="plain">{{ item.article_no }}</el-tag>
          <el-tag size="small" type="info" effect="plain">{{ item.validity_status }}</el-tag>
          <el-tag v-if="item.matched_tag_ids?.length" size="small" type="success" effect="plain">
            标签 {{ tagNames(item.matched_tag_ids).join('、') }}
          </el-tag>
        </div>
        <p class="summary">{{ item.summary }}</p>
        <el-collapse>
          <el-collapse-item title="查看原文片段">
            <pre>{{ item.original_text }}</pre>
          </el-collapse-item>
        </el-collapse>
      </div>
    </div>

    <div class="panel log-panel">
      <h2>最近检索日志</h2>
      <el-table :data="logs.items || []" empty-text="暂无数据">
        <el-table-column prop="id" label="ID" width="72" align="center" />
        <el-table-column prop="query" label="查询" min-width="220" />
        <el-table-column prop="total_candidates" label="候选" width="90" align="right" />
        <el-table-column prop="unique_candidates" label="去重后" width="90" align="right" />
        <el-table-column label="最终片段" min-width="180">
          <template #default="{ row }">
            {{ row.final_segment_ids?.join(', ') }}
          </template>
        </el-table-column>
        <el-table-column label="总耗时(ms)" width="110" align="right">
          <template #default="{ row }">{{ row.timing?.total_time_ms ?? 0 }}</template>
        </el-table-column>
        <el-table-column label="查询理解(ms)" width="120" align="right">
          <template #default="{ row }">{{ row.timing?.query_understanding_time_ms ?? '-' }}</template>
        </el-table-column>
        <el-table-column label="向量化(ms)" width="110" align="right">
          <template #default="{ row }">{{ row.timing?.embedding_time_ms ?? '-' }}</template>
        </el-table-column>
        <el-table-column label="三路召回(ms)" width="120" align="right">
          <template #default="{ row }">{{ row.timing?.path_search_time_ms ?? '-' }}</template>
        </el-table-column>
        <el-table-column label="重排(ms)" width="100" align="right">
          <template #default="{ row }">{{ row.timing?.rerank_time_ms ?? '-' }}</template>
        </el-table-column>
        <el-table-column label="合并(ms)" width="100" align="right">
          <template #default="{ row }">{{ row.timing?.merge_time_ms ?? '-' }}</template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无数据" />
        </template>
      </el-table>
    </div>
  </section>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import PathResultCard from '../components/retrieval/PathResultCard.vue'
import { retrievalLogs, searchDebug } from '../api/retrieval'
import { http } from '../api'

const query = ref('海关检疫要求有哪些')
const queryUnderstandingMode = ref('local')
const validityFilter = ref('现行有效')
const topK = ref(8)
const maxCandidates = ref(24)
const loading = ref(false)
const data = ref(null)
const logs = ref({ items: [], total: 0 })
const tagNameMap = ref({})
const errorMessage = ref('')

async function runSearch() {
  if (!query.value.trim()) return
  loading.value = true
  errorMessage.value = ''
  try {
    data.value = await searchDebug({
      query: query.value,
      top_k: topK.value,
      rerank: true,
      query_understanding_mode: queryUnderstandingMode.value,
      candidate_strategy: 'light_filter',
      max_candidates: maxCandidates.value,
      validity_filter: validityFilter.value
    })
    logs.value = await retrievalLogs({ limit: 10 })
  } catch (error) {
    errorMessage.value = formatErrorMessage(error)
    ElMessage.error(errorMessage.value)
  } finally {
    loading.value = false
  }
}

function formatJson(value) {
  return JSON.stringify(value || {}, null, 2)
}

function tagNames(ids = []) {
  return ids.map((id) => tagNameMap.value[String(id)] || `ID ${id}`)
}

function formatErrorMessage(error) {
  if (error?.code === 'ECONNABORTED' || error?.message?.includes('timeout')) {
    return '检索耗时较长，已超过 120 秒。请稍后重试，或减少检索范围。'
  }
  return error?.response?.data?.detail || error?.message || '检索失败，请稍后重试'
}

function collectTagNames(nodes = [], map = {}) {
  nodes.forEach((node) => {
    map[String(node.id)] = node.name
    if (node.code) {
      map[String(node.code)] = node.name
    }
    collectTagNames(node.children || [], map)
  })
  return map
}

async function loadTagNames() {
  const tree = await http.get('/tags/tree').then((res) => res.data)
  const map = {}
  ;(tree.dimensions || []).forEach((dimension) => collectTagNames(dimension.children || [], map))
  tagNameMap.value = map
}

onMounted(async () => {
  const [logData] = await Promise.all([retrievalLogs({ limit: 10 }), loadTagNames()])
  logs.value = logData
})
</script>

<style scoped>
.path-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--cacp-margin-space-l);
  margin-bottom: var(--cacp-margin-space-l);
}

.metrics {
  display: flex;
  gap: var(--cacp-margin-space-s);
  flex-wrap: wrap;
  margin-bottom: var(--cacp-margin-space-l);
  color: var(--el-text-color-regular);
}

.filter-select {
  width: 140px;
}

.mode-select {
  width: 120px;
}

.number-input {
  width: 96px;
}

.field-hint {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.retrieval-alert {
  margin-bottom: var(--cacp-margin-space-l);
}

.log-panel {
  margin-top: var(--cacp-margin-space-l);
}

.debug-panel {
  margin-bottom: var(--cacp-margin-space-l);
}

.trace-block {
  padding: var(--cacp-padding-space-s) 0;
  border-top: 1px solid var(--el-border-color-lighter);
}

h2 {
  margin: 0 0 var(--cacp-margin-space-m);
}

.final-item {
  padding: var(--cacp-padding-space-m) 0;
  border-top: 1px solid var(--el-border-color-lighter);
}

.final-head {
  display: flex;
  justify-content: space-between;
  gap: var(--cacp-margin-space-m);
}

.badges {
  display: flex;
  flex-wrap: wrap;
  gap: var(--cacp-margin-space-s);
  margin-top: var(--cacp-margin-space-s);
}

.summary {
  line-height: 1.7;
  color: var(--el-text-color-regular);
}

pre {
  max-height: 440px;
  overflow: auto;
  white-space: pre-wrap;
  line-height: 1.7;
  color: var(--el-text-color-regular);
  word-break: break-word;
}

@media (max-width: 1200px) {
  .path-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
