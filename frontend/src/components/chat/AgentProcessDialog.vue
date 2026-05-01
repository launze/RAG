<template>
  <el-dialog
    v-model="visible"
    title="问答智能体入库与出库流程"
    width="min(1440px, 98vw)"
    class="agent-process-dialog"
  >
    <div class="dialog-body">
      <div class="flow-board">
        <div class="flow-charts">
          <section class="process-card">
            <div class="section-title">
              <strong>入库流程</strong>
              <p>从源文件到父子片段、标签关系和检索索引。</p>
            </div>
            <div class="svg-scroll">
              <svg class="process-svg" width="1040" height="250" role="img" aria-label="文档入库流程图">
                <defs>
                  <marker id="ingest-arrow" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto">
                    <path d="M0,0 L0,6 L8,3 z" class="arrow-path" />
                  </marker>
                </defs>
                <path
                  v-for="edge in ingestEdges"
                  :key="edge.id"
                  :d="edge.d"
                  class="flow-edge"
                  marker-end="url(#ingest-arrow)"
                />
                <g
                  v-for="node in ingestNodes"
                  :key="node.id"
                  :class="['svg-node', { active: activeFlowNode.id === node.id }]"
                  role="button"
                  tabindex="0"
                  @click="selectFlowNode(node)"
                  @keyup.enter="selectFlowNode(node)"
                >
                  <rect :x="node.x" :y="node.y" :width="node.w" :height="node.h" rx="8" />
                  <text :x="node.x + node.w / 2" :y="node.y + 28" text-anchor="middle">{{ node.label }}</text>
                  <text :x="node.x + node.w / 2" :y="node.y + 50" text-anchor="middle" class="node-subtitle">
                    {{ node.subtitle }}
                  </text>
                </g>
              </svg>
            </div>
          </section>

          <section class="process-card">
            <div class="section-title">
              <strong>出库流程</strong>
              <p>从用户问题到多路召回、重排和证据注入回答。</p>
            </div>
            <div class="svg-scroll">
              <svg class="process-svg" width="1040" height="380" role="img" aria-label="问答出库流程图">
                <defs>
                  <marker id="retrieve-arrow" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto">
                    <path d="M0,0 L0,6 L8,3 z" class="arrow-path" />
                  </marker>
                </defs>
                <path
                  v-for="edge in retrieveEdges"
                  :key="edge.id"
                  :d="edge.d"
                  class="flow-edge"
                  marker-end="url(#retrieve-arrow)"
                />
                <g
                  v-for="node in retrieveNodes"
                  :key="node.id"
                  :class="['svg-node', node.kind, { active: activeFlowNode.id === node.id }]"
                  role="button"
                  tabindex="0"
                  @click="selectFlowNode(node)"
                  @keyup.enter="selectFlowNode(node)"
                >
                  <rect :x="node.x" :y="node.y" :width="node.w" :height="node.h" rx="8" />
                  <text :x="node.x + node.w / 2" :y="node.y + 28" text-anchor="middle">{{ node.label }}</text>
                  <text :x="node.x + node.w / 2" :y="node.y + 50" text-anchor="middle" class="node-subtitle">
                    {{ node.subtitle }}
                  </text>
                </g>
              </svg>
            </div>
          </section>
        </div>

        <aside class="flow-detail-card">
          <span class="detail-kicker">{{ activeFlowNode.group }}</span>
          <h3>{{ activeFlowNode.label }}</h3>
          <p>{{ activeFlowNode.description }}</p>
          <ul>
            <li v-for="item in activeFlowNode.points" :key="item">{{ item }}</li>
          </ul>
          <el-tag v-if="activeFlowNode.output" effect="plain">{{ activeFlowNode.output }}</el-tag>
        </aside>
      </div>

      <el-collapse class="process-details">
        <el-collapse-item title="补充说明：入库写入哪些库" name="ingest">
          <div class="detail-columns">
            <div>
              <strong>PostgreSQL</strong>
              <p>保存文档、父段、子段、标签绑定、入库记录和调试轨迹，是业务主数据来源。</p>
            </div>
            <div>
              <strong>Weaviate</strong>
              <p>保存摘要向量和原文向量，分别支持主题级模糊召回和正文语义召回。</p>
            </div>
            <div>
              <strong>Elasticsearch</strong>
              <p>保存标题、摘要、关键词、父段上下文和原文，用于关键词与条款级召回。</p>
            </div>
          </div>
        </el-collapse-item>
        <el-collapse-item title="补充说明：多路召回分别召回什么" name="retrieve">
          <div class="detail-columns">
            <div>
              <strong>标签召回</strong>
              <p>按查询理解得到的标签，召回父段标签、子段标签及其子标签命中的跨文件片段。</p>
            </div>
            <div>
              <strong>摘要召回</strong>
              <p>召回摘要向量和摘要 ES 命中的主题相关片段，适合模糊提问。</p>
            </div>
            <div>
              <strong>原文召回</strong>
              <p>召回原文向量和原文 ES 命中的具体条款、条件、例外和时限。</p>
            </div>
            <div>
              <strong>父段补全</strong>
              <p>命中子段后补入父段标题、父段摘要和父段标签，增强上下文稳定性。</p>
            </div>
          </div>
        </el-collapse-item>
      </el-collapse>
    </div>
  </el-dialog>
</template>

<script setup>
import { computed, ref } from 'vue'

const visible = defineModel({ type: Boolean, default: false })
const selectedFlowNodeId = ref('ingest-source')

const ingestNodes = [
  {
    id: 'ingest-source',
    group: '入库流程',
    label: '源文件读取',
    subtitle: '目录/上传',
    x: 36,
    y: 55,
    w: 132,
    h: 74,
    description: '读取当前源目录或上传文件，抽取文件名、路径、正文和基础元数据。',
    points: ['支持 md、txt、docx、xlsx。', '初始化目录只重建入库状态，不删除源文件。', '文件状态进入文档管理页，用于筛选和批量入库。'],
    output: '输出：源文件正文与文档元数据'
  },
  {
    id: 'ingest-sentence',
    group: '入库流程',
    label: '全局句子编号',
    subtitle: '稳定切分',
    x: 205,
    y: 55,
    w: 132,
    h: 74,
    description: '把全文拆成带全局编号的句子，分批处理时仍使用同一套编号。',
    points: ['句子编号注入到 LLM 输入。', '跨批分段时可校验覆盖范围。', '失败回退时也按编号生成兜底片段。'],
    output: '输出：§SENT_n§ 编号句子'
  },
  {
    id: 'ingest-parent-child',
    group: '入库流程',
    label: '父子分段',
    subtitle: '主题+证据',
    x: 374,
    y: 55,
    w: 132,
    h: 74,
    description: '生成较大的父段和较精确的子段，兼顾模糊召回和回答引用。',
    points: ['父段承载主题上下文和泛召回。', '子段承载具体条款、条件和引用证据。', '子段必须挂到父段，减少片段孤立。'],
    output: '输出：gw_parent_segments / gw_segments'
  },
  {
    id: 'ingest-enrich',
    group: '入库流程',
    label: '摘要标签',
    subtitle: 'LLM 增强',
    x: 543,
    y: 55,
    w: 132,
    h: 74,
    description: '为父段和子段生成摘要、关键词，并绑定多维多级海关政策标签。',
    points: ['标签覆盖业务领域、监管对象、环节、法规形态等维度。', '父段标签用于跨文件扩展召回。', '子段标签用于精确证据召回。'],
    output: '输出：摘要、关键词、标签关系'
  },
  {
    id: 'ingest-db',
    group: '入库流程',
    label: '数据库入库',
    subtitle: '主数据',
    x: 712,
    y: 55,
    w: 132,
    h: 74,
    description: '将文档、父段、子段、标签绑定和入库轨迹写入 PostgreSQL。',
    points: ['标签页命中数读取真实标签关系。', '入库过程详情可回看每批 prompt、响应和异常。', '后端默认依赖数据库，不使用开关绕过。'],
    output: '输出：PostgreSQL 业务主数据'
  },
  {
    id: 'ingest-index',
    group: '入库流程',
    label: '索引构建',
    subtitle: '向量库+ES',
    x: 881,
    y: 55,
    w: 132,
    h: 74,
    description: '同步构建 Weaviate 向量索引和 Elasticsearch 关键词/正文索引。',
    points: ['摘要向量用于主题级召回。', '原文向量用于正文语义召回。', 'ES 用于标题、关键词、摘要、原文和父段上下文检索。'],
    output: '输出：Weaviate + Elasticsearch 索引'
  }
]

const ingestEdges = [
  { id: 'i1', d: 'M168 92 H205' },
  { id: 'i2', d: 'M337 92 H374' },
  { id: 'i3', d: 'M506 92 H543' },
  { id: 'i4', d: 'M675 92 H712' },
  { id: 'i5', d: 'M844 92 H881' },
  { id: 'i6', d: 'M778 129 C778 184 947 184 947 129' }
]

const retrieveNodes = [
  {
    id: 'retrieve-question',
    group: '出库流程',
    label: '用户问题',
    subtitle: '自然语言',
    x: 36,
    y: 38,
    w: 132,
    h: 74,
    kind: 'source',
    description: '接收用户原始问题，并结合最近对话历史构造当前检索请求。',
    points: ['支持追问上下文。', '保留上一轮依据片段摘要。', '进入工具链前先形成可检索问题。'],
    output: '输出：当前查询与短历史'
  },
  {
    id: 'retrieve-understand',
    group: '出库流程',
    label: '查询理解',
    subtitle: '改写+意图',
    x: 205,
    y: 38,
    w: 132,
    h: 74,
    kind: 'process',
    description: '识别用户意图、关键词、标签倾向、时效偏好，并生成更适合检索的改写问题。',
    points: ['抽取 must/optional terms。', '识别政策时效偏好。', '生成标签路径的候选 tag_ids。'],
    output: '输出：结构化查询理解'
  },
  {
    id: 'retrieve-dispatch',
    group: '出库流程',
    label: '多路召回调度',
    subtitle: '并行检索',
    x: 374,
    y: 38,
    w: 132,
    h: 74,
    kind: 'process',
    description: '并行启动标签、摘要、原文和父段上下文相关路径，扩大候选覆盖面。',
    points: ['不同路径独立召回，互相补充。', '每路会记录候选数量和耗时。', '失败路径可回退，不阻断整体检索。'],
    output: '输出：多路候选片段'
  },
  {
    id: 'retrieve-tag',
    group: '多路召回',
    label: '标签召回',
    subtitle: '跨文件扩展',
    x: 120,
    y: 170,
    w: 148,
    h: 78,
    kind: 'lane',
    description: '根据查询理解命中的标签，召回绑定该标签及其子标签的父段、子段。',
    points: ['父段标签会扩展到其子段。', '同类政策可跨文件聚合。', '适合“某类业务有哪些要求”这类问题。'],
    output: '召回：父段标签 + 子段标签命中的片段'
  },
  {
    id: 'retrieve-summary',
    group: '多路召回',
    label: '摘要召回',
    subtitle: '主题相关',
    x: 316,
    y: 170,
    w: 148,
    h: 78,
    kind: 'lane',
    description: '在摘要向量和摘要 ES 上召回主题相近的候选片段。',
    points: ['摘要向量适合语义相近但措辞不同的问题。', '摘要 ES 适合关键词、文件标题和父段摘要命中。', '适合模糊、宽泛、政策主题类提问。'],
    output: '召回：摘要向量 + 摘要 ES 候选'
  },
  {
    id: 'retrieve-text',
    group: '多路召回',
    label: '原文召回',
    subtitle: '条款细节',
    x: 512,
    y: 170,
    w: 148,
    h: 78,
    kind: 'lane',
    description: '在原文向量和原文 ES 上召回具体条款、条件、例外和时限。',
    points: ['原文向量适合正文语义相似。', '原文 ES 适合法规原词、数字、证号、条款词命中。', '适合“是否允许、需要什么材料、期限多久”等问题。'],
    output: '召回：原文向量 + 原文 ES 候选'
  },
  {
    id: 'retrieve-parent',
    group: '多路召回',
    label: '父段补全',
    subtitle: '上下文稳定',
    x: 708,
    y: 170,
    w: 148,
    h: 78,
    kind: 'lane',
    description: '命中子段后补入父段标题、摘要、关键词和标签，降低短片段信息不足的问题。',
    points: ['父段作为泛召回上下文。', '子段作为最终精确证据。', 'LLM 注入时同时带入父段信息。'],
    output: '补全：父段标题、摘要、标签和上下文'
  },
  {
    id: 'retrieve-merge',
    group: '出库流程',
    label: '合并去重',
    subtitle: '候选池',
    x: 430,
    y: 300,
    w: 132,
    h: 74,
    kind: 'process',
    description: '把多路候选按 stable_id、content_hash 和片段 ID 合并去重。',
    points: ['保留每个片段命中的路径。', '多路命中会增强排序信号。', '限制最大候选数，控制后续重排成本。'],
    output: '输出：去重候选池'
  },
  {
    id: 'retrieve-rerank',
    group: '出库流程',
    label: '重排筛选',
    subtitle: '相关性排序',
    x: 642,
    y: 300,
    w: 132,
    h: 74,
    kind: 'process',
    description: '使用重排模型和本地后处理信号筛选更适合回答的证据片段。',
    points: ['结合查询、摘要、原文和父段上下文。', '保留标签命中和多路命中信息。', '失败时回退到本地词项排序。'],
    output: '输出：最终证据片段'
  },
  {
    id: 'retrieve-answer',
    group: '出库流程',
    label: '证据注入回答',
    subtitle: '可追溯',
    x: 854,
    y: 300,
    w: 148,
    h: 74,
    kind: 'target',
    description: '把最终片段、父段摘要、原文和文档元数据注入回答模型，生成只基于本地证据的回答。',
    points: ['回答下方展示召回片段。', '展示注入大模型的证据内容。', '支持查看文档详情和全文预览。'],
    output: '输出：答案 + 证据链'
  }
]

const retrieveEdges = [
  { id: 'r1', d: 'M168 75 H205' },
  { id: 'r2', d: 'M337 75 H374' },
  { id: 'r3', d: 'M440 112 V135 C440 145 194 145 194 170' },
  { id: 'r4', d: 'M440 112 V170' },
  { id: 'r5', d: 'M440 112 V135 C440 145 586 145 586 170' },
  { id: 'r6', d: 'M440 112 V135 C440 145 782 145 782 170' },
  { id: 'r7', d: 'M194 248 C194 286 496 270 496 300' },
  { id: 'r8', d: 'M390 248 C390 278 496 276 496 300' },
  { id: 'r9', d: 'M586 248 C586 278 496 276 496 300' },
  { id: 'r10', d: 'M782 248 C782 286 496 270 496 300' },
  { id: 'r11', d: 'M562 337 H642' },
  { id: 'r12', d: 'M774 337 H854' }
]

const allFlowNodes = computed(() => [...ingestNodes, ...retrieveNodes])
const activeFlowNode = computed(
  () => allFlowNodes.value.find((node) => node.id === selectedFlowNodeId.value) || ingestNodes[0]
)

function selectFlowNode(node) {
  selectedFlowNodeId.value = node.id
}
</script>

<style scoped>
.dialog-body {
  display: grid;
  gap: 18px;
  max-height: calc(96vh - 110px);
  overflow: auto;
  padding-right: 4px;
}

.flow-board {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 320px;
  gap: 14px;
  align-items: start;
}

.flow-charts {
  display: grid;
  gap: 14px;
  min-width: 0;
}

.process-card,
.flow-detail-card,
.detail-columns > div {
  border: 1px solid #e5ebf2;
  border-radius: 8px;
  background: #fff;
}

.process-card {
  min-width: 0;
  padding: 14px;
  background: #fbfcfd;
}

.section-title strong {
  color: #111827;
}

.section-title p {
  margin: 6px 0 0;
  color: #475467;
  line-height: 1.65;
}

.svg-scroll {
  margin-top: 12px;
  overflow-x: auto;
  overflow-y: hidden;
  border-radius: 8px;
  background: linear-gradient(180deg, #f8fbff 0%, #eef4fb 100%);
}

.process-svg {
  display: block;
}

.flow-edge {
  fill: none;
  stroke: #7c8da5;
  stroke-width: 2;
}

.arrow-path {
  fill: #7c8da5;
}

.svg-node {
  cursor: pointer;
  outline: none;
}

.svg-node rect {
  fill: #fff;
  stroke: #b9c7d8;
  stroke-width: 1.5;
  filter: drop-shadow(0 4px 8px rgb(15 23 42 / 10%));
}

.svg-node text {
  fill: #1f2937;
  font-size: 15px;
  font-weight: 700;
  letter-spacing: 0;
  pointer-events: none;
}

.svg-node .node-subtitle {
  fill: #64748b;
  font-size: 12px;
  font-weight: 500;
}

.svg-node.lane rect {
  fill: #f7fff9;
  stroke: #81c995;
}

.svg-node.target rect {
  fill: #fff8eb;
  stroke: #f0b85f;
}

.svg-node.active rect,
.svg-node:focus rect {
  fill: #eef6ff;
  stroke: var(--el-color-primary);
  stroke-width: 2.5;
}

.flow-detail-card {
  position: sticky;
  top: 12px;
  padding: 16px;
  background: #fbfcfd;
}

.detail-kicker {
  color: var(--el-color-primary);
  font-size: 12px;
  font-weight: 700;
}

.flow-detail-card h3 {
  margin: 8px 0;
  color: #111827;
  font-size: 18px;
}

.flow-detail-card p,
.flow-detail-card li,
.detail-columns p {
  color: #475467;
  line-height: 1.65;
}

.flow-detail-card ul {
  margin: 12px 0;
  padding-left: 18px;
}

.flow-detail-card li + li {
  margin-top: 6px;
}

.process-details {
  border-top: 1px solid #e5ebf2;
}

.detail-columns {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}

.detail-columns > div {
  padding: 12px;
}

.detail-columns strong {
  color: #111827;
}

.detail-columns p {
  margin: 6px 0 0;
  font-size: 13px;
}

@media (max-width: 900px) {
  .flow-board,
  .detail-columns {
    grid-template-columns: 1fr;
  }

  .flow-detail-card {
    position: static;
  }
}

:deep(.agent-process-dialog) {
  max-width: 98vw;
}

:deep(.agent-process-dialog .el-dialog__body) {
  padding-top: 12px;
}
</style>
