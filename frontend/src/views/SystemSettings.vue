<template>
  <section>
    <div class="page-head">
      <div>
        <h1 class="page-title">系统配置</h1>
        <p>配置问答智能体默认使用的意图识别、工具规划和最终问答模型。</p>
      </div>
      <el-button type="primary" :loading="saving" @click="saveSettings">保存</el-button>
    </div>

    <div class="settings-layout">
      <div class="panel settings-panel">
        <el-form label-position="top">
          <el-form-item label="意图识别模型">
            <el-select v-model="form.intent_model_id" filterable class="model-select">
              <el-option
                v-for="model in enabledModels"
                :key="`intent-${model.id}`"
                :label="modelOptionLabel(model)"
                :value="model.id"
              >
                <div class="option-row">
                  <span>{{ model.label }}</span>
                  <small>{{ model.recommended_use || '可测试' }}</small>
                </div>
              </el-option>
            </el-select>
            <small>默认用于第一道粗分流：检索、工具或直接回答。</small>
          </el-form-item>

          <el-form-item label="工具规划模型">
            <el-select v-model="form.tool_model_id" filterable class="model-select">
              <el-option
                v-for="model in enabledModels"
                :key="`tool-${model.id}`"
                :label="modelOptionLabel(model)"
                :value="model.id"
              >
                <div class="option-row">
                  <span>{{ model.label }}</span>
                  <small>{{ model.recommended_use || '可测试' }}</small>
                </div>
              </el-option>
            </el-select>
            <small>默认用于选择具体工具、组织工具参数和检索改写。</small>
          </el-form-item>

          <el-form-item label="问答模型">
            <el-select v-model="form.answer_model_id" filterable class="model-select">
              <el-option
                v-for="model in enabledModels"
                :key="`answer-${model.id}`"
                :label="modelOptionLabel(model)"
                :value="model.id"
              >
                <div class="option-row">
                  <span>{{ model.label }}</span>
                  <small>{{ model.recommended_use || '可测试' }}</small>
                </div>
              </el-option>
            </el-select>
            <small>默认用于最终总结回答和通用问答。</small>
          </el-form-item>
        </el-form>
      </div>

      <div class="panel comparison-panel">
        <h2>推荐取舍</h2>
        <div class="comparison-grid">
          <div>
            <strong>小模型做意图，大模型做规划</strong>
            <p>性价比和响应时间更平衡。第一步只做粗分流，耗时和成本低；需要工具时再用大模型保证参数和工具选择稳定。</p>
          </div>
          <div>
            <strong>小模型同时做规划</strong>
            <p>更便宜更快，但复杂追问、全文预览、统计和文件筛选更容易选错工具或参数。</p>
          </div>
          <div>
            <strong>大模型全程处理</strong>
            <p>最稳，但每次简单闲聊或直接回答也要付出大模型延迟和成本。</p>
          </div>
        </div>
      </div>
    </div>

    <div class="panel model-panel">
      <div class="panel-head">
        <h2>可用模型</h2>
        <el-button :loading="loading" @click="loadSettings">刷新</el-button>
      </div>
      <el-table :data="models" v-loading="loading">
        <el-table-column prop="label" label="模型" min-width="180" />
        <el-table-column prop="provider" label="服务商" width="120" />
        <el-table-column prop="model" label="模型 ID" min-width="220" />
        <el-table-column prop="recommended_use" label="建议用途" width="130" />
        <el-table-column label="状态" width="130" fixed="right">
          <template #default="{ row }">
            <el-switch
              v-model="row.enabled"
              :loading="updatingModelId === row.id"
              inline-prompt
              active-text="启用"
              inactive-text="禁用"
              @change="(value) => toggleModel(row, value)"
            />
          </template>
        </el-table-column>
      </el-table>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { getSystemSettings, updateSystemModel, updateSystemSettings } from '../api/system'

const loading = ref(false)
const saving = ref(false)
const updatingModelId = ref('')
const models = ref([])
const enabledModels = computed(() => models.value.filter((model) => model.enabled !== false))
const form = reactive({
  intent_model_id: '',
  tool_model_id: '',
  answer_model_id: ''
})

onMounted(loadSettings)

async function loadSettings() {
  loading.value = true
  try {
    const response = await getSystemSettings()
    applySettings(response)
  } finally {
    loading.value = false
  }
}

async function saveSettings() {
  saving.value = true
  try {
    const response = await updateSystemSettings({ ...form })
    applySettings(response)
    ElMessage.success('系统配置已保存')
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || error.message || '保存系统配置失败')
  } finally {
    saving.value = false
  }
}

async function toggleModel(model, enabled) {
  updatingModelId.value = model.id
  try {
    const response = await updateSystemModel(model.id, { enabled })
    applySettings(response)
    ElMessage.success(`${model.label}已${enabled ? '启用' : '禁用'}`)
  } catch (error) {
    model.enabled = !enabled
    ElMessage.error(error?.response?.data?.detail || error.message || '更新模型状态失败')
  } finally {
    updatingModelId.value = ''
  }
}

function applySettings(response) {
  models.value = response.models || []
  form.intent_model_id = response.intent_model_id || ''
  form.tool_model_id = response.tool_model_id || ''
  form.answer_model_id = response.answer_model_id || ''
}

function modelOptionLabel(model) {
  return model.label
}
</script>

<style scoped>
.page-head,
.panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--cacp-margin-space-l);
  margin-bottom: var(--cacp-margin-space-l);
}

.page-head p {
  margin: 6px 0 0;
  color: var(--el-text-color-secondary);
}

.settings-layout {
  display: grid;
  grid-template-columns: minmax(360px, 520px) minmax(0, 1fr);
  gap: var(--cacp-margin-space-l);
  align-items: start;
  margin-bottom: var(--cacp-margin-space-l);
}

.settings-panel small {
  display: block;
  margin-top: 6px;
  color: var(--el-text-color-secondary);
  line-height: 1.5;
}

.model-select {
  width: 100%;
}

.option-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.option-row small {
  color: var(--el-text-color-secondary);
}

.comparison-panel h2,
.model-panel h2 {
  margin: 0;
  font-size: 18px;
}

.comparison-grid {
  display: grid;
  gap: var(--cacp-margin-space-m);
  margin-top: var(--cacp-margin-space-m);
}

.comparison-grid > div {
  padding: var(--cacp-padding-space-m);
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--cacp-border-radius-base);
  background: var(--el-fill-color-extra-light);
}

.comparison-grid p {
  margin: 6px 0 0;
  color: var(--el-text-color-secondary);
  line-height: 1.7;
}

@media (max-width: 1080px) {
  .settings-layout {
    grid-template-columns: 1fr;
  }
}
</style>
