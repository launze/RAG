<template>
  <section class="chat-page">
    <div class="panel tech-summary">
      <div class="tech-main">
        <div>
          <strong>海关政策问答智能体</strong>
          <p>已接入父子分段、标签体系、摘要/原文多路召回和证据注入；完整入库与出库流程可在更多中查看。</p>
        </div>
        <el-button type="primary" link @click="techDialogVisible = true">
          更多
        </el-button>
      </div>
    </div>
    <div class="chat-layout">
      <div class="panel chat-panel">
        <div class="messages">
          <div v-for="message in messages" :key="message.id" :class="['message', message.role]">
            <strong v-if="message.role !== 'status'">
              {{ message.role === 'user' ? '用户' : '助手' }}
              <span v-if="message.modelLabel" class="model-label">{{ message.modelLabel }}</span>
            </strong>
            <div v-else class="status-message">
              <span class="status-dot" :class="{ running: message.running }"></span>
              {{ message.content }}
            </div>
            <div
              v-if="message.role === 'assistant'"
              class="message-content markdown-body"
              v-html="renderMarkdown(message.content)"
            ></div>
            <div v-if="message.role === 'assistant' && hasAnswerEvidence(message)" class="answer-evidence">
              <el-tabs>
                <el-tab-pane :label="`召回片段 ${message.evidence.sources.length}`">
                  <div class="evidence-list">
                    <div
                      v-for="item in message.evidence.sources"
                      :key="item.segment_id"
                      class="evidence-item"
                    >
                      <div class="evidence-head">
                        <strong>{{ item.title || item.filename }}</strong>
                        <el-tag size="small" type="success">{{ item.score }}</el-tag>
                      </div>
                      <div class="badges">
                        <el-tag v-if="item.parent_title" size="small" effect="plain">
                          父段：{{ item.parent_title }}
                        </el-tag>
                        <el-tag
                          v-for="path in item.source_paths || []"
                          :key="path"
                          size="small"
                          effect="plain"
                        >
                          {{ pathLabel(path) }}
                        </el-tag>
                        <el-tag v-if="item.article_no" size="small" type="warning" effect="plain">
                          {{ item.article_no }}
                        </el-tag>
                        <el-tag size="small" type="info" effect="plain">{{ item.validity_status }}</el-tag>
                      </div>
                      <p>{{ item.summary }}</p>
                      <el-collapse>
                        <el-collapse-item title="原文片段">
                          <pre>{{ item.original_text }}</pre>
                        </el-collapse-item>
                      </el-collapse>
                    </div>
                  </div>
                </el-tab-pane>
                <el-tab-pane :label="`注入大模型 ${message.evidence.injectedSegments.length}`">
                  <div class="evidence-list">
                    <div
                      v-for="item in message.evidence.injectedSegments"
                      :key="`${item.index}-${item.segment_id}`"
                      class="evidence-item"
                    >
                      <div class="evidence-head">
                        <strong>[{{ item.index }}] {{ item.title || item.filename }}</strong>
                        <el-tag size="small" effect="plain">片段 {{ item.segment_id }}</el-tag>
                      </div>
                      <div class="badges">
                        <el-tag v-if="item.article_no" size="small" type="warning" effect="plain">
                          {{ item.article_no }}
                        </el-tag>
                        <el-tag v-if="item.parent_title" size="small" effect="plain">
                          父段：{{ item.parent_title }}
                        </el-tag>
                        <el-tag v-if="item.section_path" size="small" effect="plain">{{ item.section_path }}</el-tag>
                        <el-tag size="small" type="info" effect="plain">{{ item.validity_status }}</el-tag>
                      </div>
                      <div class="injected-block">
                        <div class="prompt-line">摘要：{{ item.summary || '无' }}</div>
                        <div class="prompt-line">原文：{{ item.original_text }}</div>
                      </div>
                    </div>
                  </div>
                </el-tab-pane>
                <el-tab-pane :label="`文档详情 ${message.evidence.documents.length}`">
                  <div class="document-list">
                    <div
                      v-for="doc in message.evidence.documents"
                      :key="doc.document_id"
                      class="document-item"
                    >
                      <div class="evidence-head">
                        <strong>{{ doc.title || doc.filename }}</strong>
                        <el-tag size="small" type="info" effect="plain">{{ doc.validity_status }}</el-tag>
                      </div>
                      <dl class="document-meta">
                        <div>
                          <dt>文件</dt>
                          <dd>{{ doc.filename }}</dd>
                        </div>
                        <div>
                          <dt>发文字号</dt>
                          <dd>{{ doc.regulation_number || '-' }}</dd>
                        </div>
                        <div>
                          <dt>发布部门</dt>
                          <dd>{{ doc.issuing_authority || '-' }}</dd>
                        </div>
                        <div>
                          <dt>发布日期</dt>
                          <dd>{{ doc.publish_date || '-' }}</dd>
                        </div>
                        <div>
                          <dt>实施日期</dt>
                          <dd>{{ doc.effective_date || '-' }}</dd>
                        </div>
                        <div>
                          <dt>效力级别</dt>
                          <dd>{{ doc.effect_level || '-' }}</dd>
                        </div>
                        <div>
                          <dt>来源路径</dt>
                          <dd>{{ doc.relative_path || '-' }}</dd>
                        </div>
                        <div>
                          <dt>命中片段</dt>
                          <dd>{{ formatMatchedSegments(doc.matched_segments) }}</dd>
                        </div>
                      </dl>
                    </div>
                  </div>
                </el-tab-pane>
              </el-tabs>
            </div>
            <div v-if="message.role === 'assistant' && message.followupQuestions?.length" class="followup-panel">
              <span>继续追问</span>
              <div class="followup-list">
                <el-button
                  v-for="question in message.followupQuestions"
                  :key="question"
                  size="small"
                  plain
                  :disabled="loading"
                  @click="askFollowup(question)"
                >
                  {{ question }}
                </el-button>
              </div>
            </div>
            <p v-else-if="message.role === 'user'" class="message-content">{{ message.content }}</p>
          </div>
        </div>
        <div class="model-row">
          <div class="model-field">
            <span>意图识别</span>
            <el-select v-model="intentModelId" placeholder="意图模型" :loading="modelsLoading" filterable>
              <el-option
                v-for="model in models"
                :key="`intent-${model.id}`"
                :label="modelOptionLabel(model)"
                :value="model.id"
              />
            </el-select>
            <small>{{ selectedModelHint(intentModelId) }}</small>
          </div>
          <div class="model-field">
            <span>工具规划</span>
            <el-select v-model="toolModelId" placeholder="规划模型" :loading="modelsLoading" filterable>
              <el-option
                v-for="model in models"
                :key="`tool-${model.id}`"
                :label="modelOptionLabel(model)"
                :value="model.id"
              />
            </el-select>
            <small>{{ selectedModelHint(toolModelId) }}</small>
          </div>
          <div class="model-field">
            <span>问答总结</span>
            <el-select v-model="answerModelId" placeholder="问答模型" :loading="modelsLoading" filterable>
              <el-option
                v-for="model in models"
                :key="`answer-${model.id}`"
                :label="modelOptionLabel(model)"
                :value="model.id"
              />
            </el-select>
            <small>{{ selectedModelHint(answerModelId) }}</small>
          </div>
        </div>
        <div class="composer">
          <el-input v-model="query" type="textarea" :rows="3" placeholder="输入你的问题" @keyup.ctrl.enter="send" />
          <el-button type="primary" :loading="loading" @click="send">发送</el-button>
        </div>
      </div>

      <aside class="panel debug-sidebar">
        <div class="debug-header">
          <h2>调试</h2>
          <el-button size="small" @click="clearDebugEvents">清空</el-button>
        </div>
        <div class="current-step">
          <span class="status-dot" :class="{ running: loading }"></span>
          {{ currentStep || '等待提问' }}
        </div>
        <el-scrollbar class="debug-scroll">
          <div v-if="!debugEvents.length" class="debug-empty">暂无调试事件</div>
          <div v-for="item in debugEvents" :key="item.id" class="debug-event">
            <div class="event-topline">
              <span class="event-type">{{ item.data.type }}</span>
              <span class="event-time">{{ item.data.elapsed_ms }}ms</span>
            </div>
            <strong>{{ item.data.title }}</strong>
            <div v-if="modelBadges(item.data).length" class="debug-models">
              <el-tag
                v-for="badge in modelBadges(item.data)"
                :key="`${item.id}-${badge.label}`"
                size="small"
                effect="plain"
              >
                {{ badge.label }}：{{ badge.value }}
              </el-tag>
            </div>
            <RetrievalToolDebug
              v-if="item.data.type === 'tool_result' && item.data.payload?.tool_name === 'knowledge_query'"
              :payload="item.data.payload"
            />
            <pre v-else>{{ formatJson(item.data.payload) }}</pre>
          </div>
        </el-scrollbar>
      </aside>
    </div>
    <el-drawer
      v-model="previewVisible"
      size="54%"
      direction="rtl"
      :title="previewTitle"
      class="fulltext-drawer"
    >
      <el-skeleton v-if="previewLoading" :rows="12" animated />
      <template v-else-if="previewDocument">
        <div class="preview-meta">
          <span>{{ previewDocument.metadata?.regulation_number || '未记录发文字号' }}</span>
          <span>{{ previewDocument.metadata?.publish_date || '未记录发布日期' }}</span>
          <span>{{ previewDocument.metadata?.validity_status || '未知时效' }}</span>
          <span>{{ previewDocument.char_count }} 字</span>
        </div>
        <el-input v-model="previewKeyword" placeholder="在全文中查找" clearable class="preview-search" />
        <pre class="fulltext-preview">{{ highlightedPreviewText }}</pre>
      </template>
      <el-empty v-else description="暂无全文" />
    </el-drawer>
    <AgentProcessDialog v-model="techDialogVisible" />
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { listChatModels, streamChatDebug } from '../api/chat'
import { getSystemSettings } from '../api/system'
import { getDocumentFulltext } from '../api/tools'
import AgentProcessDialog from '../components/chat/AgentProcessDialog.vue'
import RetrievalToolDebug from '../components/retrieval/RetrievalToolDebug.vue'
import { marked } from 'marked'
import DOMPurify from 'dompurify'

marked.setOptions({
  breaks: true,
  gfm: true
})

const query = ref('海关检疫要求')
const loading = ref(false)
const modelsLoading = ref(false)
const models = ref([])
const intentModelId = ref('')
const toolModelId = ref('')
const answerModelId = ref('')
const messages = ref([])
const debugEvents = ref([])
const currentStep = ref('')
const pendingEvidence = ref(null)
const techDialogVisible = ref(false)
const previewVisible = ref(false)
const previewLoading = ref(false)
const previewDocument = ref(null)
const previewTitle = ref('全文预览')
const previewKeyword = ref('')
const highlightedPreviewText = computed(() => {
  const text = previewDocument.value?.text || ''
  const keyword = previewKeyword.value.trim()
  if (!keyword) return text
  const lines = text.split(/\r?\n/)
  const matched = lines.filter((line) => line.includes(keyword))
  return matched.length ? matched.join('\n') : '未找到匹配内容'
})

onMounted(async () => {
  modelsLoading.value = true
  try {
    const [modelOptions, settings] = await Promise.all([listChatModels(), getSystemSettings()])
    models.value = filterChatOnlyModels(modelOptions)
    intentModelId.value = settings.intent_model_id || models.value[0]?.id || ''
    toolModelId.value = settings.tool_model_id || models.value[0]?.id || ''
    answerModelId.value = settings.answer_model_id || models.value[0]?.id || ''
  } finally {
    modelsLoading.value = false
  }
})

function filterChatOnlyModels(modelOptions) {
  return modelOptions
}

function modelOptionLabel(model) {
  return model.label
}

function selectedModelHint(modelId) {
  const model = models.value.find((item) => item.id === modelId)
  if (!model) return ''
  return model.recommended_use || '可测试'
}

async function send() {
  if (!query.value.trim()) return
  const userText = query.value.trim()
  const history = buildRequestHistory()
  messages.value.push({ id: Date.now(), role: 'user', content: userText })
  query.value = ''
  loading.value = true
  debugEvents.value = []
  currentStep.value = '接收问题'
  pendingEvidence.value = null
  const statusMessage = {
    id: Date.now() + 1,
    role: 'status',
    content: '接收问题',
    running: true
  }
  const assistantMessage = {
    id: Date.now() + 2,
    role: 'assistant',
    content: '',
    modelLabel: ''
  }
  messages.value.push(statusMessage)
  try {
    await streamChatDebug(
      {
        query: userText,
        history,
        intent_model_id: intentModelId.value || null,
        tool_model_id: toolModelId.value || null,
        answer_model_id: answerModelId.value || null
      },
      (event) => {
      if (event.data.type !== 'answer_delta') {
        debugEvents.value.push({ id: `${Date.now()}-${debugEvents.value.length}`, ...event })
      }
      currentStep.value = event.data.title
      updateMessage(statusMessage.id, { content: stepMessage(event.data) })
      if (event.data.type === 'answer_start') {
        const response = event.data.payload
        ensureMessage(assistantMessage)
        attachEvidence(assistantMessage.id, pendingEvidence.value)
        updateMessage(assistantMessage.id, { modelLabel: response.model?.label || '' })
      }
      if (event.data.type === 'answer_delta') {
        const response = event.data.payload
        ensureMessage(assistantMessage)
        attachEvidence(assistantMessage.id, pendingEvidence.value)
        appendMessageContent(assistantMessage.id, response.delta || '')
        updateMessage(assistantMessage.id, {
          modelLabel: response.model?.label || getMessage(assistantMessage.id)?.modelLabel || ''
        })
      }
      if (event.data.type === 'tool_result') {
        handleFrontendActions(event.data.payload?.frontend_actions || [])
        if (event.data.payload?.tool_name === 'knowledge_query') {
          pendingEvidence.value = extractAnswerEvidence(event.data.payload)
          attachEvidence(assistantMessage.id, pendingEvidence.value)
        }
      }
      if (event.data.type === 'answer') {
        const response = event.data.payload
        handleFrontendActions(response.frontend_actions || [])
        ensureMessage(assistantMessage)
        const currentAssistant = getMessage(assistantMessage.id)
        updateMessage(assistantMessage.id, {
          modelLabel: response.model?.label || currentAssistant?.modelLabel || '',
          content: currentAssistant?.content || response.answer,
          evidence: extractAnswerEvidence(response, pendingEvidence.value),
          followupQuestions: response.followup_questions || []
        })
        updateMessage(statusMessage.id, {
          content: '回答完成',
          running: false
        })
      }
      if (event.data.type === 'done') {
        updateMessage(statusMessage.id, {
          content: '完成',
          running: false
        })
      }
      if (event.data.type === 'error') {
        ensureMessage(assistantMessage)
        updateMessage(assistantMessage.id, {
          content: `执行失败：${event.data.payload.message}`
        })
        updateMessage(statusMessage.id, {
          content: '执行失败',
          running: false
        })
      }
      }
    )
  } finally {
    loading.value = false
    updateMessage(statusMessage.id, { running: false })
  }
}

async function handleFrontendActions(actions = []) {
  for (const action of actions) {
    if (action.type === 'document_preview') {
      await openDocumentPreview(action)
    }
  }
}

async function openDocumentPreview(action) {
  previewVisible.value = true
  previewLoading.value = true
  previewTitle.value = action.title || '全文预览'
  previewKeyword.value = ''
  try {
    previewDocument.value = await getDocumentFulltext({
      document_id: action.document_id || undefined,
      relative_path: action.relative_path || undefined,
      offset: 0,
      limit: 100000
    })
    previewTitle.value = previewDocument.value.title || previewDocument.value.filename || previewTitle.value
  } finally {
    previewLoading.value = false
  }
}

function clearDebugEvents() {
  debugEvents.value = []
  if (!loading.value) {
    currentStep.value = ''
  }
}

function buildRequestHistory() {
  return messages.value
    .filter((message) => ['user', 'assistant'].includes(message.role) && message.content?.trim())
    .slice(-8)
    .map((message) => ({
      role: message.role,
      content: buildHistoryContent(message)
    }))
}

function buildHistoryContent(message) {
  if (message.role !== 'assistant') {
    return message.content
  }
  const evidence = message.evidence || {}
  const sourceLines = (evidence.injectedSegments || evidence.sources || [])
    .slice(0, 4)
    .map((item, index) => {
      const title = item.title || item.filename || '未知文件'
      const article = item.article_no || item.section_path || `片段 ${item.segment_id}`
      const summary = item.summary || item.original_text || ''
      return `[${index + 1}] ${title} ${article}：${String(summary).slice(0, 240)}`
    })
  if (!sourceLines.length) {
    return message.content
  }
  return `${message.content}\n\n上一轮依据片段：\n${sourceLines.join('\n')}`
}

function askFollowup(question) {
  query.value = question
  send()
}

function ensureMessage(message) {
  if (!messages.value.some((item) => item.id === message.id)) {
    messages.value.push({ ...message })
  }
}

function getMessage(id) {
  return messages.value.find((message) => message.id === id)
}

function updateMessage(id, patch) {
  const message = getMessage(id)
  if (message) {
    Object.assign(message, patch)
  }
}

function appendMessageContent(id, delta) {
  const message = getMessage(id)
  if (message) {
    message.content += delta
  }
}

function attachEvidence(id, evidence) {
  if (!evidence) return
  const message = getMessage(id)
  if (message) {
    message.evidence = evidence
  }
}

function extractAnswerEvidence(payload = {}, fallback = null) {
  return {
    sources: payload.sources || fallback?.sources || [],
    injectedSegments: payload.injected_segments || fallback?.injectedSegments || [],
    documents: payload.documents || fallback?.documents || [],
    pathDetails: payload.path_details || fallback?.pathDetails || {}
  }
}

function hasAnswerEvidence(message) {
  const evidence = message.evidence || {}
  return Boolean(
    evidence.sources?.length ||
    evidence.injectedSegments?.length ||
    evidence.documents?.length ||
    Object.keys(evidence.pathDetails || {}).length
  )
}

const pathLabels = {
  tag_summary_vector: '标签摘要向量',
  summary_hybrid: '摘要混合召回',
  text_hybrid: '原文混合召回',
  es_on_summary: '摘要 ES',
  vector_on_summary: '摘要向量',
  es_on_text: '原文 ES',
  vector_on_text: '原文向量'
}

function pathLabel(path) {
  return pathLabels[path] || path
}

function formatMatchedSegments(items = []) {
  return items
    .map((item) => `${item.article_no || item.section_path || `片段 ${item.segment_id}`}（${item.score}）`)
    .join('、')
}

function stepMessage(data) {
  const payload = data.payload || {}
  if (data.type === 'step') return '已接收问题'
  if (data.type === 'tool_call' && payload.name === 'knowledge_query') return '正在检索知识库'
  if (data.type === 'tool_call' && payload.name === 'declaration_query') return '正在查询报关单能力'
  if (data.type === 'tool_call' && payload.name === 'commodity_classify') return '正在调用商品归类辅助'
  if (data.type === 'tool_result' && payload.tool_name === 'knowledge_query') return `检索完成，候选 ${payload.total_candidates ?? 0} 条，去重 ${payload.unique_candidates ?? 0} 条`
  if (data.type === 'tool_result' && payload.tool_name === 'declaration_query') return '报关单查询能力返回'
  if (data.type === 'tool_result' && payload.tool_name === 'commodity_classify') return '商品归类辅助返回'
  if (data.type === 'tool_result' && payload.tool_name === 'knowledge_stats') return '知识库统计返回'
  if (data.type === 'tool_result' && payload.tool_name === 'document_lookup') return '文档查找返回'
  if (data.type === 'tool_result' && payload.tool_name === 'document_fulltext') return '全文预览已准备'
  if (data.type === 'tool_result' && payload.tool_name === 'document_list_by_filter') return `文档列表返回 ${payload.total ?? 0} 条`
  if (data.type === 'tool_result' && payload.tool_name === 'source_file_status') return '源文件状态返回'
  if (data.type === 'tool_result') return '工具返回'
  if (data.type === 'tool_call' && payload.name === 'chat_completion') return `正在调用大模型：${payload.arguments?.model || ''}`
  if (data.type === 'answer_start') return `开始生成回答：${payload.model?.label || ''}`
  if (data.type === 'answer_delta') return '正在生成回答'
  if (data.type === 'model_result') return '大模型返回完成'
  if (data.type === 'answer') return '回答完成'
  if (data.type === 'done') return '完成'
  if (data.type === 'error') return '执行失败'
  return data.title || '处理中'
}

function formatJson(value) {
  return JSON.stringify(value, null, 2)
}

function modelBadges(data) {
  const payload = data.payload || {}
  if (data.type === 'step') {
    return [
      { label: '意图', value: modelLabel(payload.intent_model_id) },
      { label: '规划', value: modelLabel(payload.tool_model_id) },
      { label: '问答', value: modelLabel(payload.answer_model_id) }
    ].filter((item) => item.value)
  }
  if (data.type === 'agent_plan') {
    return [
      { label: '意图', value: modelLabel(payload.intent_model_id) },
      { label: '规划', value: modelLabel(payload.tool_model_id) }
    ].filter((item) => item.value)
  }
  if (data.type === 'tool_call' && payload.name === 'chat_completion') {
    return [{ label: '问答', value: modelLabel(payload.arguments?.model_id) }].filter((item) => item.value)
  }
  if (data.type === 'answer_start' || data.type === 'model_result') {
    return [{ label: '问答', value: payload.model?.label || modelLabel(payload.model?.id) }].filter((item) => item.value)
  }
  return []
}

function modelLabel(modelId) {
  if (!modelId) return ''
  const model = models.value.find((item) => item.id === modelId)
  return model ? model.label : modelId
}

function renderMarkdown(value) {
  const html = marked.parse(value || '')
  return DOMPurify.sanitize(html)
}
</script>

<style scoped>
.chat-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(380px, 440px);
  gap: var(--cacp-margin-space-l);
  align-items: start;
}

.tech-summary {
  margin-bottom: 16px;
}

.tech-main {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}

.tech-main strong {
  color: #111827;
}

.tech-main p {
  margin: 6px 0 0;
  color: #475467;
  line-height: 1.65;
}

.chat-panel {
  min-width: 0;
  display: grid;
  grid-template-rows: minmax(480px, 1fr) auto auto;
}

.messages {
  min-height: 480px;
  max-height: calc(100vh - 230px);
  overflow: auto;
  padding-right: var(--cacp-padding-space-xs);
}

.message {
  max-width: 760px;
  margin-bottom: var(--cacp-margin-space-l);
  padding: var(--cacp-padding-space-m);
  border-radius: var(--cacp-border-radius-base);
  background: var(--el-table-value-bg-color);
  border: 1px solid var(--el-border-color-lighter);
}

.message.user {
  margin-left: auto;
  background: var(--el-table-check-bg);
  border-color: var(--el-color-primary-light-8);
}

.message.status {
  max-width: none;
  padding: var(--cacp-padding-space-s) var(--cacp-padding-space-m);
  background: var(--el-table-value-bg-color);
  border: 1px solid var(--el-border-color);
}

.status-message {
  display: flex;
  align-items: center;
  gap: var(--cacp-margin-space-s);
  color: var(--el-text-color-regular);
  font-size: 13px;
}

.message-content {
  margin: var(--cacp-margin-space-s) 0 0;
  line-height: 1.7;
}

.message p {
  white-space: pre-wrap;
}

.markdown-body {
  color: var(--el-text-color-primary);
}

.markdown-body :deep(*) {
  letter-spacing: 0;
}

.markdown-body :deep(p),
.markdown-body :deep(ul),
.markdown-body :deep(ol),
.markdown-body :deep(blockquote),
.markdown-body :deep(pre),
.markdown-body :deep(table) {
  margin: var(--cacp-margin-space-s) 0 0;
}

.markdown-body :deep(h1),
.markdown-body :deep(h2),
.markdown-body :deep(h3),
.markdown-body :deep(h4) {
  margin: var(--cacp-margin-space-m) 0 var(--cacp-margin-space-s);
  line-height: 1.35;
}

.markdown-body :deep(h1) {
  font-size: 20px;
}

.markdown-body :deep(h2) {
  font-size: 18px;
}

.markdown-body :deep(h3) {
  font-size: 16px;
}

.markdown-body :deep(ul),
.markdown-body :deep(ol) {
  padding-left: 22px;
}

.markdown-body :deep(li + li) {
  margin-top: var(--cacp-margin-space-xs);
}

.markdown-body :deep(code) {
  padding: 2px var(--cacp-padding-space-xs);
  border-radius: var(--el-border-radius-base);
  background: var(--el-fill-color-light);
  color: var(--el-text-color-regular);
  font-size: 0.92em;
}

.markdown-body :deep(pre) {
  max-width: 100%;
  padding: var(--cacp-padding-space-m);
  overflow: auto;
  border-radius: var(--cacp-border-radius-base);
  background: var(--el-text-color-primary);
  color: var(--el-color-white);
  line-height: 1.6;
}

.markdown-body :deep(pre code) {
  padding: 0;
  background: transparent;
  color: inherit;
}

.markdown-body :deep(blockquote) {
  padding-left: var(--cacp-padding-space-m);
  border-left: 3px solid var(--el-border-color-hover);
  color: var(--el-text-color-regular);
}

.markdown-body :deep(table) {
  display: block;
  max-width: 100%;
  overflow: auto;
  border-collapse: collapse;
}

.markdown-body :deep(th),
.markdown-body :deep(td) {
  padding: var(--cacp-padding-space-s);
  border: 1px solid var(--el-border-color);
  text-align: left;
  vertical-align: top;
}

.markdown-body :deep(th) {
  background: var(--el-table-label-bg-color);
  font-weight: 700;
}

.answer-evidence {
  margin-top: var(--cacp-margin-space-l);
  padding-top: var(--cacp-padding-space-m);
  border-top: 1px solid var(--el-border-color);
}

.answer-evidence :deep(.el-tabs__header) {
  margin-bottom: var(--cacp-margin-space-s);
}

.followup-panel {
  display: grid;
  gap: var(--cacp-margin-space-s);
  margin-top: var(--cacp-margin-space-m);
  padding-top: var(--cacp-padding-space-m);
  border-top: 1px solid var(--el-border-color-lighter);
}

.followup-panel > span {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.followup-list {
  display: flex;
  flex-wrap: wrap;
  gap: var(--cacp-margin-space-s);
}

.followup-list :deep(.el-button) {
  max-width: 100%;
  margin-left: 0;
  white-space: normal;
  text-align: left;
  line-height: 1.4;
}

.evidence-list,
.document-list {
  display: grid;
  gap: var(--cacp-margin-space-s);
}

.evidence-item,
.document-item {
  padding: var(--cacp-padding-space-m);
  border: 1px solid var(--el-border-color);
  border-radius: var(--cacp-border-radius-base);
  background: var(--el-bg-color);
}

.evidence-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--cacp-margin-space-s);
}

.evidence-head strong {
  min-width: 0;
  color: var(--el-text-color-primary);
  font-size: 14px;
  line-height: 1.45;
}

.badges {
  display: flex;
  flex-wrap: wrap;
  gap: var(--cacp-margin-space-s);
  margin-top: var(--cacp-margin-space-s);
}

.evidence-item p {
  margin: var(--cacp-margin-space-s) 0 0;
  color: var(--el-text-color-regular);
  font-size: 13px;
  line-height: 1.65;
  white-space: pre-wrap;
}

.evidence-item pre {
  max-height: 320px;
  margin: 0;
  overflow: auto;
  color: var(--el-text-color-regular);
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-word;
}

.injected-block {
  display: grid;
  gap: var(--cacp-margin-space-s);
  margin-top: var(--cacp-margin-space-s);
  padding: var(--cacp-padding-space-s);
  border-radius: var(--cacp-border-radius-base);
  background: var(--el-table-value-bg-color);
  color: var(--el-text-color-regular);
  font-size: 13px;
  line-height: 1.65;
  white-space: pre-wrap;
}

.prompt-line {
  word-break: break-word;
}

.document-meta {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--cacp-margin-space-s) var(--cacp-margin-space-l);
  margin: var(--cacp-margin-space-m) 0 0;
}

.document-meta div {
  min-width: 0;
}

.document-meta dt {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.document-meta dd {
  margin: var(--cacp-margin-space-xs) 0 0;
  color: var(--el-text-color-regular);
  font-size: 13px;
  line-height: 1.5;
  word-break: break-word;
}

.model-label {
  margin-left: var(--cacp-margin-space-s);
  color: var(--el-text-color-secondary);
  font-size: 12px;
  font-weight: 500;
}

.model-row {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--cacp-margin-space-s);
  margin-top: var(--cacp-margin-space-l);
  padding-top: var(--cacp-padding-space-m);
  border-top: 1px solid var(--el-border-color-lighter);
}

.model-field {
  display: grid;
  gap: 6px;
  min-width: 0;
}

.model-field span {
  color: var(--el-text-color-primary);
  font-size: 13px;
  font-weight: 600;
}

.model-field small {
  min-height: 18px;
  overflow: hidden;
  color: var(--el-text-color-secondary);
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.composer {
  display: grid;
  grid-template-columns: 1fr 96px;
  gap: var(--cacp-margin-space-s);
  margin-top: var(--cacp-margin-space-s);
  align-items: stretch;
}

.composer :deep(.el-button) {
  height: 100%;
}

.debug-sidebar {
  position: sticky;
  top: 86px;
  min-width: 0;
  max-height: calc(100vh - 108px);
  overflow: hidden;
}

.debug-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.debug-header h2 {
  margin: 0;
  font-size: 16px;
}

.current-step {
  display: flex;
  gap: 8px;
  align-items: center;
  margin-top: var(--cacp-margin-space-m);
  padding: var(--cacp-padding-space-s) var(--cacp-padding-space-m);
  border-radius: var(--cacp-border-radius-base);
  background: var(--el-table-value-bg-color);
  color: var(--el-text-color-primary);
  font-size: 13px;
}

.status-dot {
  width: 8px;
  height: 8px;
  border-radius: 999px;
  background: var(--el-text-color-secondary);
}

.status-dot.running {
  background: var(--el-color-primary);
}

.debug-scroll {
  height: calc(100vh - 218px);
  margin-top: var(--cacp-margin-space-m);
}

.debug-empty {
  padding: var(--cacp-padding-space-l) 0;
  color: var(--el-text-color-secondary);
  font-size: 13px;
}

.debug-event {
  margin-bottom: var(--cacp-margin-space-m);
  padding: var(--cacp-padding-space-m);
  border: 1px solid var(--el-border-color);
  border-radius: var(--cacp-border-radius-base);
  background: var(--el-bg-color);
}

.event-topline {
  display: flex;
  justify-content: space-between;
  margin-bottom: var(--cacp-margin-space-s);
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.event-type {
  color: var(--el-color-primary);
  font-weight: 700;
}

.debug-event strong {
  display: block;
  margin-bottom: var(--cacp-margin-space-s);
  font-size: 13px;
}

.debug-models {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: var(--cacp-margin-space-s);
}

.debug-event pre {
  max-height: 360px;
  margin: 0;
  overflow: auto;
  color: var(--el-text-color-regular);
  font-size: 12px;
  line-height: 1.5;
  white-space: pre-wrap;
  word-break: break-word;
}

.preview-meta {
  display: flex;
  flex-wrap: wrap;
  gap: var(--cacp-margin-space-s);
  margin-bottom: var(--cacp-margin-space-m);
  color: var(--el-text-color-secondary);
  font-size: 13px;
}

.preview-search {
  margin-bottom: var(--cacp-margin-space-m);
}

.fulltext-preview {
  min-height: 60vh;
  max-height: calc(100vh - 220px);
  margin: 0;
  overflow: auto;
  white-space: pre-wrap;
  word-break: break-word;
  line-height: 1.8;
  color: var(--el-text-color-primary);
  font-size: 14px;
}

@media (max-width: 720px) {
  .tech-main {
    flex-direction: column;
  }

  .chat-layout {
    grid-template-columns: 1fr;
  }

  .composer {
    grid-template-columns: 1fr;
  }

  .debug-sidebar {
    position: static;
    max-height: none;
  }

  .model-row {
    grid-template-columns: 1fr;
  }

  .debug-scroll {
    height: 520px;
  }

  .document-meta {
    grid-template-columns: 1fr;
  }
}
</style>
