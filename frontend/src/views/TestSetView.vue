<template>
  <section>
    <h1 class="page-title">测试评估</h1>
    <div class="toolbar search-panel">
      <el-input-number v-model="limit" :min="5" :max="200" />
      <el-button :loading="generating" @click="generate">生成测试集</el-button>
      <el-input-number v-model="topK" :min="1" :max="50" />
      <el-button type="primary" :loading="evaluating" @click="evaluate">运行评估</el-button>
    </div>

    <div class="panel metrics">
      <span>样本 {{ testsets.total || 0 }}</span>
      <span>可评估 {{ results.metrics?.evaluable_total ?? evaluableTotal }}</span>
      <span>Recall@K {{ results.metrics?.recall_at_k ?? '-' }}</span>
      <span>MRR {{ results.metrics?.mrr ?? '-' }}</span>
      <span>Top K {{ results.metrics?.top_k ?? topK }}</span>
    </div>

    <div class="table-panel">
      <el-table :data="rows" empty-text="暂无数据">
        <el-table-column prop="id" label="ID" width="72" align="center" />
        <el-table-column prop="question" label="问题" min-width="320" />
        <el-table-column prop="category" label="类别" width="120" />
        <el-table-column prop="task_type" label="类型" width="130" />
        <el-table-column prop="expected_tool" label="预期工具" width="130" />
        <el-table-column prop="expected_segment_id" label="期望片段" width="110" align="center" />
        <el-table-column label="命中" width="90" align="center">
          <template #default="{ row }">
            <el-tag :type="hitTagType(row)" effect="plain">
              {{ hitLabel(row) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="rank" label="排名" width="90" align="center" />
        <template #empty>
          <el-empty description="暂无数据" />
        </template>
      </el-table>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { evaluateTestsets, generateTestsets, listTestsets } from '../api/testsets'

const testsets = ref({ items: [], total: 0 })
const results = ref({ metrics: {}, items: [] })
const limit = ref(30)
const topK = ref(5)
const generating = ref(false)
const evaluating = ref(false)

const rows = computed(() => {
  if (results.value.items?.length) return results.value.items
  return (testsets.value.items || []).map((item) => ({
    ...item,
    hit: item.evaluable ? false : null,
    rank: null
  }))
})

const evaluableTotal = computed(() => (testsets.value.items || []).filter((item) => item.evaluable).length)

function hitTagType(row) {
  if (row.hit === null || row.hit === undefined) return 'info'
  return row.hit ? 'success' : 'danger'
}

function hitLabel(row) {
  if (row.hit === null || row.hit === undefined) return '不计'
  return row.hit ? '是' : '否'
}

async function load() {
  testsets.value = await listTestsets()
}

async function generate() {
  generating.value = true
  try {
    await generateTestsets({ limit: limit.value })
    await load()
    results.value = { metrics: {}, items: [] }
    ElMessage.success('测试集已生成')
  } finally {
    generating.value = false
  }
}

async function evaluate() {
  evaluating.value = true
  try {
    results.value = await evaluateTestsets({ top_k: topK.value })
  } finally {
    evaluating.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.metrics {
  display: flex;
  gap: var(--cacp-margin-space-s);
  flex-wrap: wrap;
  margin-bottom: var(--cacp-margin-space-l);
  color: var(--el-text-color-regular);
}
</style>
