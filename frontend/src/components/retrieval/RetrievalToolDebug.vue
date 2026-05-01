<template>
  <div class="retrieval-debug">
    <div class="query-box">
      <div>
        <span>检索问题</span>
        <strong>{{ payload.debug_trace?.query_understanding?.rewritten_query || '-' }}</strong>
      </div>
      <el-tag v-if="payload.debug_trace?.query_understanding?.followup_of" size="small" effect="plain">
        追问：{{ payload.debug_trace.query_understanding.followup_of }}
      </el-tag>
      <el-tag v-if="payload.debug_trace?.query_understanding?.followup_rewrite_fallback" size="small" type="warning" effect="plain">
        兜底改写
      </el-tag>
    </div>

    <div class="metrics">
      <span>候选 {{ payload.total_candidates ?? 0 }}</span>
      <span>去重 {{ payload.unique_candidates ?? 0 }}</span>
      <span>策略 {{ payload.candidate_strategy || '-' }}</span>
      <span>总耗时 {{ payload.timing?.total_time_ms ?? 0 }}ms</span>
      <span>重排 {{ payload.timing?.rerank_time_ms ?? 0 }}ms</span>
    </div>

    <div class="path-grid">
      <div v-for="path in paths" :key="path.name" class="path-box">
        <div class="path-head">
          <strong>{{ path.label }}</strong>
          <span>{{ path.detail?.time_ms ?? 0 }}ms · {{ path.detail?.count ?? 0 }}条</span>
        </div>
        <div v-if="!path.detail?.segments?.length" class="empty">暂无结果</div>
        <div v-for="segment in path.detail?.segments || []" :key="segment.segment_id" class="path-segment">
          <div class="segment-head">
            <span>{{ segment.rank_in_path?.[path.name] || '-' }}. {{ segment.title || segment.filename }}</span>
            <el-tag size="small" effect="plain">{{ segment.raw_scores?.[path.name] || segment.score }}</el-tag>
          </div>
          <p>{{ segment.summary }}</p>
        </div>
      </div>
    </div>

    <el-collapse>
      <el-collapse-item title="查询理解 JSON">
        <pre>{{ formatJson(payload.debug_trace?.query_understanding) }}</pre>
      </el-collapse-item>
      <el-collapse-item title="分路召回日志">
        <div v-for="(pathTrace, pathName) in payload.debug_trace?.paths || {}" :key="pathName" class="trace-block">
          <strong>{{ pathLabel(pathName) }}</strong>
          <pre>{{ formatJson(pathTrace) }}</pre>
        </div>
      </el-collapse-item>
      <el-collapse-item title="候选合并">
        <pre>{{ formatJson(payload.debug_trace?.merge) }}</pre>
      </el-collapse-item>
      <el-collapse-item title="重排输入与输出">
        <pre>{{ formatJson(payload.debug_trace?.rerank) }}</pre>
      </el-collapse-item>
      <el-collapse-item title="最终片段">
        <div v-for="item in payload.sources || []" :key="item.segment_id" class="final-segment">
          <div class="segment-head">
            <strong>{{ item.title || item.filename }}</strong>
            <el-tag size="small" type="success">{{ item.score }}</el-tag>
          </div>
          <div class="badges">
            <el-tag v-for="path in item.source_paths || []" :key="path" size="small" effect="plain">
              {{ pathLabel(path) }}
            </el-tag>
            <el-tag v-if="item.article_no" size="small" type="warning" effect="plain">{{ item.article_no }}</el-tag>
            <el-tag v-if="item.matched_tag_ids?.length" size="small" type="success" effect="plain">
              标签 {{ item.matched_tag_ids.join(',') }}
            </el-tag>
          </div>
          <p>{{ item.summary }}</p>
          <el-collapse>
            <el-collapse-item title="原文片段">
              <pre>{{ item.original_text }}</pre>
            </el-collapse-item>
          </el-collapse>
        </div>
      </el-collapse-item>
      <el-collapse-item title="完整检索 Trace">
        <pre>{{ formatJson(payload) }}</pre>
      </el-collapse-item>
    </el-collapse>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  payload: { type: Object, default: () => ({}) }
})

const pathLabels = {
  tag_summary_vector: '标签摘要向量',
  summary_hybrid: '摘要混合召回',
  text_hybrid: '原文混合召回'
}

const paths = computed(() =>
  Object.entries(pathLabels).map(([name, label]) => ({
    name,
    label,
    detail: props.payload.path_details?.[name]
  }))
)

function pathLabel(path) {
  return pathLabels[path] || path
}

function formatJson(value) {
  return JSON.stringify(value || {}, null, 2)
}
</script>

<style scoped>
.retrieval-debug {
  display: grid;
  gap: var(--cacp-margin-space-m);
}

.query-box {
  display: grid;
  gap: var(--cacp-margin-space-s);
  padding: var(--cacp-padding-space-m);
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--cacp-border-radius-base);
  background: var(--el-table-value-bg-color);
}

.query-box div {
  display: grid;
  gap: var(--cacp-margin-space-xs);
}

.query-box span {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.query-box strong {
  color: var(--el-text-color-primary);
  font-size: 13px;
  line-height: 1.5;
  word-break: break-word;
}

.metrics,
.badges {
  display: flex;
  flex-wrap: wrap;
  gap: var(--cacp-margin-space-s);
}

.metrics span {
  padding: var(--cacp-padding-space-xs) var(--cacp-padding-space-s);
  border-radius: var(--cacp-border-radius-base);
  background: var(--el-table-value-bg-color);
  color: var(--el-text-color-regular);
  font-size: 12px;
}

.path-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: var(--cacp-margin-space-s);
}

.path-box {
  padding: var(--cacp-padding-space-m);
  border: 1px solid var(--el-border-color);
  border-radius: var(--cacp-border-radius-base);
  background: var(--el-bg-color);
}

.path-head,
.segment-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--cacp-margin-space-s);
}

.path-head span {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.path-segment,
.final-segment {
  padding: var(--cacp-padding-space-m) 0;
  border-top: 1px solid var(--el-border-color-lighter);
}

.path-segment p,
.final-segment p {
  margin: var(--cacp-margin-space-s) 0 0;
  color: var(--el-text-color-regular);
  font-size: 13px;
  line-height: 1.55;
}

.empty {
  padding: var(--cacp-padding-space-m) 0;
  color: var(--el-text-color-secondary);
  text-align: center;
}

.trace-block {
  padding: var(--cacp-padding-space-s) 0;
  border-top: 1px solid var(--el-border-color-lighter);
}

pre {
  max-height: 320px;
  margin: 0;
  overflow: auto;
  color: var(--el-text-color-regular);
  font-size: 12px;
  line-height: 1.5;
  white-space: pre-wrap;
  word-break: break-word;
}
</style>
