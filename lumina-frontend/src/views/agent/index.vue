<template>
  <div class="agent-list-page">
    <PageHeader :title="t('agent.list')" />

    <LumTablePanel
      :search-model="queryForm"
      :data="tableData"
      :loading="loading"
      :pagination="pagination"
      :search-fields="searchFields"
      @search="reloadSearch"
      @reset="handleReset"
      @page-change="handlePageChange"
      @size-change="handleSizeChange"
    >
      <template #toolbar-left>
        <el-button type="primary" @click="handleCreate">
          <el-icon><Plus /></el-icon>
          {{ t('agent.create') }}
        </el-button>
      </template>

      <el-table-column prop="agentId" label="ID" width="80" />
      <el-table-column prop="agentName" :label="t('agent.name')" />
      <el-table-column prop="agentType" :label="t('agent.type')" width="130" />
      <el-table-column :label="t('agent.externalProtocol')" width="120">
        <template #default="{ row }">
          <el-tag v-if="row.external" size="small" type="warning">{{ getExternalProtocol(row) }}</el-tag>
          <span v-else style="color: var(--lumina-text-muted)">—</span>
        </template>
      </el-table-column>
      <el-table-column :label="t('agent.runtimePrompt')" min-width="220">
        <template #default="{ row }">
          <div class="prompt-cell">
            <template v-if="activePromptMap[getPromptKey(row.agentType)]">
              <el-tag size="small" type="success">{{ t('agent.promptActive') }}</el-tag>
              <span class="prompt-name">
                {{ activePromptMap[getPromptKey(row.agentType)]?.name }}
                v{{ activePromptMap[getPromptKey(row.agentType)]?.version }}
              </span>
            </template>
            <template v-else>
              <el-tag size="small" type="info">{{ t('agent.promptFallback') }}</el-tag>
              <span class="prompt-name">prompts/{{ getPromptKey(row.agentType) }}.txt</span>
            </template>
          </div>
        </template>
      </el-table-column>
      <el-table-column prop="description" :label="t('agent.description')" show-overflow-tooltip />
      <el-table-column prop="status" :label="t('common.status')" width="90">
        <template #default="{ row }">
          <el-switch
            :model-value="row.status === 1"
            :loading="row._switching"
            @change="(val: boolean) => handleStatusToggle(row, val)"
          />
        </template>
      </el-table-column>
      <el-table-column prop="createTime" :label="t('common.createTime')" width="180" />
      <el-table-column :label="t('common.actions')" width="330" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" @click="handleView(row)">{{ t('common.view') }}</el-button>
          <el-button link type="primary" @click="handleEdit(row)">{{ t('common.edit') }}</el-button>
          <el-button link type="success" @click="handleExportBundle(row)">{{ t('share.exportBundle') }}</el-button>
          <el-button v-if="row.external && getExternalProtocol(row) !== 'PI_RUNTIME'" link type="warning" :loading="externalLoading" @click="handleTestExternal(row)">
            {{ t('agent.externalTest') }}
          </el-button>
          <el-button
            v-if="row.external && getExternalProtocol(row) === 'A2A'"
            link
            type="warning"
            @click="handleDiscoverCard(row)"
          >
            {{ t('agent.externalDiscover') }}
          </el-button>
          <el-button link type="danger" @click="handleDelete(row)">{{ t('common.delete') }}</el-button>
        </template>
      </el-table-column>
    </LumTablePanel>

    <!-- 外部 Agent 连通性测试结果 -->
    <el-dialog v-model="testDialogVisible" :title="t('agent.externalTest')" width="520px">
      <el-descriptions v-if="testResult" :column="1" border>
        <el-descriptions-item :label="t('agent.testSuccess')">
          <el-tag :type="testResult.success ? 'success' : 'danger'" size="small">
            {{ testResult.success ? t('common.success') : t('agent.testFailed') }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item v-if="testResult.status != null" :label="t('agent.testStatus')">
          {{ testResult.status }}
        </el-descriptions-item>
        <el-descriptions-item v-if="testResult.latencyMs != null" :label="t('agent.testLatency')">
          {{ testResult.latencyMs }} ms
        </el-descriptions-item>
        <el-descriptions-item v-if="testResult.error" :label="t('agent.testError')">
          {{ testResult.error }}
        </el-descriptions-item>
        <el-descriptions-item v-if="testResult.preview" :label="t('agent.testPreview')">
          <span style="white-space: pre-wrap; word-break: break-all">{{ testResult.preview }}</span>
        </el-descriptions-item>
      </el-descriptions>
    </el-dialog>

    <!-- 外部 Agent 能力卡片（A2A 发现结果） -->
    <el-dialog v-model="cardDialogVisible" :title="t('agent.externalDiscover')" width="560px">
      <el-descriptions v-if="cardResult" :column="1" border>
        <el-descriptions-item :label="t('agent.cardName')">{{ cardResult.name || '—' }}</el-descriptions-item>
        <el-descriptions-item :label="t('agent.description')">
          {{ cardResult.description || '—' }}
        </el-descriptions-item>
        <el-descriptions-item :label="t('agent.cardUrl')">{{ cardResult.url || '—' }}</el-descriptions-item>
        <el-descriptions-item v-if="cardResult.skills?.length" :label="t('agent.cardSkills')">
          <div v-for="(s, i) in cardResult.skills" :key="i" class="card-skill">
            <strong>{{ s.name }}</strong>
            <span style="color: var(--lumina-text-muted)"> {{ s.description }}</span>
          </div>
        </el-descriptions-item>
      </el-descriptions>
      <div class="form-tip" style="margin-top: 12px">{{ t('agent.cardNotSavedTip') }}</div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">

defineOptions({ name: 'AgentList' })
import { reactive, ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'
import { listAgents, deleteAgent, updateAgent, testExternalAgent, discoverExternalAgentCard } from '@/api/modules/agent'
import { exportBundle } from '@/api/modules/share'
import { getActivePrompt, type PromptVO } from '@/api/modules/prompt'
import type { AgentVO, QueryAgentDTO, ExternalAgentCardVO, ExternalTestVO } from '@/types/api'
import { useTable } from '@/composables/useTable'
import { PageHeader, LumTablePanel, type SearchField } from '@/components/common'

const router = useRouter()
const { t } = useI18n()

const queryForm = reactive<QueryAgentDTO>({
  agentName: '',
  agentType: ''
})

const searchFields = computed<SearchField[]>(() => [
  { prop: 'agentName', label: t('agent.name'), type: 'input', placeholder: t('common.pleaseInput') },
  {
    prop: 'agentType',
    label: t('agent.type'),
    type: 'select',
    placeholder: t('common.pleaseSelect'),
    options: [
      { label: 'ReAct', value: 'ReAct' },
      { label: 'Simple', value: 'simple' },
      { label: 'Tool', value: 'tool' },
      { label: 'PlanAndExecute', value: 'PlanAndExecute' },
      { label: 'External', value: 'External' }
    ]
  }
])

/** 解析外部 Agent 的协议（externalConfig 为 JSON 字符串） */
const externalProtocolCache = new Map<number, string>()
const getExternalProtocol = (row: AgentVO): string => {
  if (!row.external) return ''
  if (externalProtocolCache.has(row.agentId)) return externalProtocolCache.get(row.agentId)!
  let protocol = ''
  try {
    protocol = row.externalConfig ? (JSON.parse(row.externalConfig).protocol || '') : ''
  } catch {
    protocol = ''
  }
  externalProtocolCache.set(row.agentId, protocol)
  return protocol
}

// 外部 Agent 测试连接 / 发现卡片
const testDialogVisible = ref(false)
const testResult = ref<ExternalTestVO | null>(null)
const cardDialogVisible = ref(false)
const cardResult = ref<ExternalAgentCardVO | null>(null)
const externalLoading = ref(false)

const handleTestExternal = async (row: AgentVO) => {
  try {
    await ElMessageBox.confirm(t('agent.testConfirm', { name: row.agentName }), t('common.tip'), { type: 'warning' })
  } catch {
    return // 用户取消
  }
  externalLoading.value = true
  try {
    const res = await testExternalAgent(row.agentId)
    testResult.value = res.data || null
    testDialogVisible.value = true
  } catch {
    // 拦截器已弹错
  } finally {
    externalLoading.value = false
  }
}

const handleDiscoverCard = async (row: AgentVO) => {
  try {
    const res = await discoverExternalAgentCard(row.agentId)
    cardResult.value = res.data || null
    cardDialogVisible.value = true
  } catch {
    // 拦截器已弹错
  }
}

const { loading, tableData, pagination, loadData } = useTable<AgentVO>(
  (params) => listAgents({ ...queryForm, ...params })
)

const activePromptMap = ref<Record<string, PromptVO | null>>({})

const getPromptKey = (agentType?: string) => (agentType || '').toLowerCase()

const loadPromptUsage = async () => {
  const promptNames = Array.from(new Set(tableData.value.map((item) => getPromptKey(item.agentType)).filter(Boolean)))
  await Promise.all(promptNames.map(async (name) => {
    try {
      const res = await getActivePrompt(name)
      activePromptMap.value[name] = res.data || null
    } catch {
      activePromptMap.value[name] = null
    }
  }))
}

const reloadData = async () => {
  await loadData()
  await loadPromptUsage()
}

// 搜索/重置：pageNum 归 1 后重新加载列表与 prompt 用量（等价于 useTable.search 再附加 prompt 刷新）
const reloadSearch = async () => {
  pagination.pageNum = 1
  await reloadData()
}

const handlePageChange = async (page: number) => {
  pagination.pageNum = page
  await reloadData()
}

const handleSizeChange = async (size: number) => {
  pagination.pageSize = size
  pagination.pageNum = 1
  await reloadData()
}

const handleCreate = () => router.push('/agent/create')
const handleView = (row: AgentVO) => router.push(`/agent/detail/${row.agentId}`)
const handleEdit = (row: AgentVO) => router.push(`/agent/edit/${row.agentId}`)

const handleExportBundle = async (row: AgentVO) => {
  try {
    const res: any = await exportBundle(row.agentId)
    const url = URL.createObjectURL(res.data as Blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `lumina-bundle-${row.agentName}.zip`
    link.click()
    URL.revokeObjectURL(url)
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.message ?? t('common.saveFailed'))
  }
}

const handleDelete = async (row: AgentVO) => {  try {
    await ElMessageBox.confirm(t('agent.deleteConfirm'), t('common.tip'), { type: 'warning' })
  } catch {
    return // 用户取消
  }
  try {
    await deleteAgent(row.agentId)
    ElMessage.success(t('common.success'))
    reloadData()
  } catch {
    // 拦截器已弹错
  }
}

const handleReset = () => {
  queryForm.agentName = ''
  queryForm.agentType = ''
  reloadSearch()
}

const handleStatusToggle = async (row: any, val: boolean) => {
  row._switching = true
  try {
    await updateAgent(row.agentId, { status: val ? 1 : 0 })
    row.status = val ? 1 : 0
    ElMessage.success(val ? t('common.enableSuccess') : t('common.disableSuccess'))
  } catch {
    // handled by interceptor
  } finally {
    row._switching = false
  }
}

onMounted(() => reloadData())
</script>

<style scoped>
.prompt-cell {
  display: flex;
  align-items: center;
  gap: var(--lumina-spacing-sm);
}

.prompt-name {
  color: var(--lumina-text-secondary);
  font-size: var(--lumina-font-size-sm);
}

.card-skill {
  margin-bottom: 4px;
}
</style>
