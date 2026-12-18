<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { listToolCatalog, saveToolCatalogEntry, type ToolCatalogConfig } from '@/api/modules/tools'

defineEmits<{ close: [] }>()

const tools = ref<ToolCatalogConfig[]>([])
const editing = ref(false)
const creating = ref(false)
const busy = ref(false)
const error = ref('')
const form = ref({ name: '', label: '', description: '', category: '', kind: 'MCP' as ToolCatalogConfig['kind'],
  enabled: true, parameters: '', config: '' })

function edit(tool?: ToolCatalogConfig) {
  creating.value = !tool
  editing.value = true
  error.value = ''
  form.value = {
    name: tool?.name ?? '',
    label: tool?.label ?? '',
    description: tool?.description ?? '',
    category: tool?.category ?? '',
    kind: tool?.kind ?? 'MCP',
    enabled: tool?.enabled ?? true,
    parameters: JSON.stringify(tool?.parameters ?? { type: 'object', properties: {} }, null, 2),
    config: JSON.stringify(tool?.config ?? {}, null, 2),
  }
}

async function load() {
  tools.value = (await listToolCatalog()).data
}

async function run(action: () => Promise<void>) {
  if (busy.value) return
  error.value = ''
  busy.value = true
  try {
    await action()
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '操作失败'
  } finally {
    busy.value = false
  }
}

function parseObject(value: string, label: string): Record<string, unknown> {
  try {
    const parsed: unknown = JSON.parse(value)
    if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
      return parsed as Record<string, unknown>
    }
  } catch {
    // Report the form field instead of the parser internals.
  }
  throw new Error(label + '须为合法的 JSON 对象')
}

function save() {
  return run(async () => {
    const { name, label, description, category, kind, enabled, parameters, config } = form.value
    if (!/^[a-zA-Z0-9_-]{1,64}$/.test(name) || !label.trim() || !description.trim()) {
      throw new Error('请填写显示名称和描述，工具名称须为 1 至 64 位字母、数字、连字符或下划线')
    }
    if (!/^[a-zA-Z0-9_.-]{1,64}$/.test(category)) {
      throw new Error('工具分类须为 1 至 64 位字母、数字、句点、连字符或下划线')
    }
    if (creating.value && tools.value.some(tool => tool.name === name)) {
      throw new Error('工具名称已存在，请编辑现有工具')
    }
    await saveToolCatalogEntry(name, {
      label: label.trim(),
      description: description.trim(),
      category,
      kind,
      enabled,
      parameters: parseObject(parameters, '参数 Schema'),
      config: parseObject(config, '执行配置'),
    })
    editing.value = false
    ElMessage.success('工具已保存，下一轮对话生效')
    await load()
  })
}

onMounted(() => run(load))
</script>

<template>
  <el-drawer :model-value="true" size="min(680px, 100%)" title="工具目录管理" @close="$emit('close')">
    <div v-loading="busy" class="tool-panel">
      <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon />
      <el-form v-if="editing" label-position="top" @submit.prevent="save">
        <el-form-item label="工具名称" required>
          <el-input v-model.trim="form.name" :disabled="!creating" maxlength="64" />
        </el-form-item>
        <el-form-item label="显示名称" required>
          <el-input v-model.trim="form.label" maxlength="100" />
        </el-form-item>
        <el-form-item label="描述" required>
          <el-input v-model.trim="form.description" type="textarea" maxlength="500" />
        </el-form-item>
        <el-form-item label="分类" required>
          <el-input v-model.trim="form.category" maxlength="64" />
        </el-form-item>
        <el-form-item label="执行类型">
          <el-select v-model="form.kind">
            <el-option label="提示词工作流" value="WORKFLOW" />
            <el-option label="只读 MCP 工具" value="MCP" />
            <el-option label="金融数据工作流" value="FLOW" />
            <el-option label="智眸知识库" value="KNOWLEDGE" />
          </el-select>
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="form.enabled" />
        </el-form-item>
        <el-form-item label="参数 JSON Schema">
          <el-input v-model="form.parameters" type="textarea" :rows="6" />
        </el-form-item>
        <el-form-item label="执行配置 JSON">
          <el-input v-model="form.config" type="textarea" :rows="8" />
        </el-form-item>
        <el-button type="primary" native-type="submit" :loading="busy">保存</el-button>
        <el-button :disabled="busy" @click="editing = false">取消</el-button>
      </el-form>
      <template v-else>
        <div>
          <el-button type="primary" :disabled="busy" @click="edit()">新增工具</el-button>
          <el-button :disabled="busy" @click="run(load)">刷新</el-button>
        </div>
        <el-empty v-if="!busy && !tools.length && !error" description="暂无已配置工具" />
        <el-table v-if="tools.length" :data="tools" row-key="name">
          <el-table-column label="工具" min-width="170">
            <template #default="{ row }">
              <div>{{ row.label }}</div>
              <small>{{ row.name }}</small>
            </template>
          </el-table-column>
          <el-table-column prop="category" label="分类" min-width="90" />
          <el-table-column label="状态" width="84">
            <template #default="{ row }">
              <el-tag :type="row.enabled ? 'success' : 'info'">{{ row.enabled ? '启用' : '停用' }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="76">
            <template #default="{ row }">
              <el-button link type="primary" :disabled="busy" @click="edit(row)">编辑</el-button>
            </template>
          </el-table-column>
        </el-table>
      </template>
    </div>
  </el-drawer>
</template>

<style scoped lang="scss">
.tool-panel {
  display: grid;
  gap: var(--lumina-spacing-md);
}

small {
  color: var(--lumina-text-secondary);
}
</style>
