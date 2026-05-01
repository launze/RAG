<template>
  <div class="path-card">
    <div class="path-head">
      <strong>{{ title }}</strong>
      <span class="muted">{{ result?.time_ms ?? 0 }}ms · {{ result?.count ?? 0 }}条</span>
    </div>
    <div v-if="!result?.segments?.length" class="empty">暂无结果</div>
    <div v-for="item in result.segments" :key="item.segment_id" class="result-row">
      <div class="row-top">
        <span>{{ item.rank_in_path[pathName] || '-' }}. {{ item.title || item.filename }}</span>
        <el-tag size="small">{{ item.raw_scores[pathName] || item.score }}</el-tag>
      </div>
      <p>{{ item.summary }}</p>
    </div>
  </div>
</template>

<script setup>
defineProps({
  title: { type: String, required: true },
  pathName: { type: String, required: true },
  result: { type: Object, default: () => ({ segments: [] }) }
})
</script>

<style scoped>
.path-card {
  min-height: 230px;
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color);
  border-radius: var(--cacp-border-radius-base);
  padding: var(--cacp-padding-space-m);
}

.path-head,
.row-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--cacp-margin-space-s);
}

.result-row {
  padding: var(--cacp-padding-space-s) 0;
  border-top: 1px solid var(--el-border-color-lighter);
}

.result-row p {
  margin: var(--cacp-margin-space-s) 0 0;
  color: var(--el-text-color-regular);
  line-height: 1.5;
  font-size: 13px;
}

.empty {
  padding: var(--cacp-padding-space-xl) 0;
  color: var(--el-text-color-secondary);
  text-align: center;
}
</style>
