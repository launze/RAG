<template>
  <section>
    <div class="page-head">
      <div>
        <h1 class="page-title">标签体系</h1>
        <p class="muted">多维、多级的海关政策标签体系，覆盖业务领域、监管对象、监管环节、法规形态、政策属性、区域场景和时效状态。</p>
      </div>
      <el-button :loading="loading" @click="loadTree">
        <el-icon><Refresh /></el-icon>
      </el-button>
    </div>

    <div class="dimension-strip">
      <button
        v-for="dimension in dimensions"
        :key="dimension.code"
        class="dimension-tab"
        :class="{ active: activeDimension?.code === dimension.code }"
        @click="selectDimension(dimension)"
      >
        <strong>{{ dimension.name }}</strong>
        <span>{{ dimension.tag_count || dimension.count || 0 }} 个标签 · {{ dimension.match_count || 0 }} 个命中</span>
      </button>
    </div>

    <div class="tag-layout">
      <div class="panel tree-panel">
        <div class="panel-title">
          <h2>{{ activeDimension?.name || '维度' }}</h2>
          <small class="muted">{{ activeDimension?.description }}</small>
        </div>
        <el-tree
          :data="activeDimension?.children || []"
          node-key="id"
          :props="{ label: 'name', children: 'children' }"
          default-expand-all
          highlight-current
          @node-click="loadSegments"
        >
          <template #default="{ data }">
            <span class="tree-node">
              <span>{{ data.name }}</span>
              <small class="muted">{{ data.count || 0 }}</small>
            </span>
          </template>
        </el-tree>
      </div>

      <div class="panel detail-panel">
        <template v-if="selected">
          <div class="tag-detail-head">
            <div>
              <span class="dimension-label">{{ selected.dimension_name }}</span>
              <h2>{{ selected.name }}</h2>
            </div>
            <el-tag effect="plain">L{{ selected.level }}</el-tag>
          </div>
          <p class="description">{{ selected.description }}</p>
          <div class="keyword-row" v-if="selected.keywords?.length">
            <el-tag v-for="keyword in selected.keywords" :key="keyword" size="small" effect="plain">{{ keyword }}</el-tag>
          </div>

          <el-divider />

          <h3>关联片段</h3>
          <el-empty v-if="!segments.length && !segmentLoading" description="暂无命中片段" />
          <el-skeleton v-if="segmentLoading" :rows="4" animated />
          <div v-for="item in segments" v-else :key="item.segment_id" class="segment-row">
            <strong>{{ item.title || item.filename }}</strong>
            <p>{{ item.summary || item.text || item.original_text }}</p>
          </div>
        </template>
        <el-empty v-else description="选择一个标签查看说明和关联片段" />
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { Refresh } from '@element-plus/icons-vue'
import { http } from '../api'

const taxonomy = ref({ dimensions: [] })
const activeCode = ref('')
const selected = ref(null)
const segments = ref([])
const loading = ref(false)
const segmentLoading = ref(false)

const dimensions = computed(() => taxonomy.value.dimensions || [])
const activeDimension = computed(() => dimensions.value.find((item) => item.code === activeCode.value) || dimensions.value[0])

function selectDimension(dimension) {
  activeCode.value = dimension.code
  selected.value = null
  segments.value = []
}

async function loadSegments(data) {
  selected.value = data
  segments.value = []
  segmentLoading.value = true
  try {
    const response = await http.get(`/tags/${encodeURIComponent(data.id)}/segments`).then((res) => res.data)
    segments.value = response.segments || []
  } finally {
    segmentLoading.value = false
  }
}

async function loadTree() {
  loading.value = true
  try {
    taxonomy.value = await http.get('/tags/tree').then((res) => res.data)
    if (!activeCode.value && dimensions.value.length) {
      activeCode.value = dimensions.value[0].code
    }
  } finally {
    loading.value = false
  }
}

onMounted(loadTree)
</script>

<style scoped>
.page-head {
  display: flex;
  justify-content: space-between;
  gap: var(--cacp-margin-space-l);
  align-items: flex-start;
  margin-bottom: var(--cacp-margin-space-l);
}

.page-head p {
  max-width: 880px;
  margin: calc(var(--cacp-margin-space-s) * -1) 0 0;
  line-height: 1.7;
}

.dimension-strip {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: var(--cacp-margin-space-s);
  margin-bottom: var(--cacp-margin-space-l);
}

.dimension-tab {
  min-height: 68px;
  padding: var(--cacp-padding-space-m);
  text-align: left;
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color);
  border-radius: var(--cacp-border-radius-base);
  cursor: pointer;
}

.dimension-tab strong,
.dimension-tab span {
  display: block;
}

.dimension-tab strong {
  color: var(--el-text-color-primary);
}

.dimension-tab span {
  margin-top: var(--cacp-margin-space-s);
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.dimension-tab.active {
  border-color: var(--el-color-primary);
  background: var(--el-table-check-bg);
}

.tag-layout {
  display: grid;
  grid-template-columns: 380px minmax(0, 1fr);
  gap: var(--cacp-margin-space-l);
}

.panel-title {
  margin-bottom: var(--cacp-margin-space-m);
}

h2,
h3 {
  margin: 0;
}

.panel-title small {
  display: block;
  margin-top: var(--cacp-margin-space-s);
  line-height: 1.5;
}

.tree-panel {
  position: sticky;
  top: 86px;
  min-height: 560px;
  max-height: calc(100vh - 108px);
  overflow: auto;
}

.tree-node {
  display: flex;
  gap: var(--cacp-margin-space-s);
  align-items: center;
  justify-content: space-between;
  width: 100%;
  padding-right: var(--cacp-padding-space-s);
}

.tag-detail-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--cacp-margin-space-m);
}

.dimension-label {
  display: block;
  margin-bottom: var(--cacp-margin-space-s);
  color: var(--el-color-primary);
  font-size: 13px;
  font-weight: 600;
}

.description {
  margin: var(--cacp-margin-space-m) 0 0;
  color: var(--el-text-color-regular);
  line-height: 1.7;
}

.keyword-row {
  display: flex;
  flex-wrap: wrap;
  gap: var(--cacp-margin-space-s);
  margin-top: var(--cacp-margin-space-l);
}

.segment-row {
  padding: var(--cacp-padding-space-m) 0;
  border-top: 1px solid var(--el-border-color-lighter);
}

.segment-row:first-of-type {
  border-top: 0;
}

.segment-row p {
  margin: var(--cacp-margin-space-s) 0 0;
  line-height: 1.7;
}

@media (max-width: 980px) {
  .tag-layout {
    grid-template-columns: 1fr;
  }
}
</style>
