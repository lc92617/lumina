<template>
  <div class="agent-form-page">
    <page-header :title="pageTitle">
      <el-button @click="handleBack">{{ t('agent.form.back') }}</el-button>
    </page-header>

    <el-card v-loading="loading">
      <el-form :model="formData" :rules="formRules" ref="formRef" label-width="120px">
        <el-divider content-position="left">{{ t('agent.form.basicInfo') }}</el-divider>

        <el-form-item :label="t('agent.name')" prop="agentName">
          <el-input v-model="formData.agentName" :placeholder="t('agent.form.namePlaceholder')" />
        </el-form-item>

        <el-form-item :label="t('agent.type')" prop="agentType">
          <el-select v-model="formData.agentType" :placeholder="t('agent.form.typePlaceholder')" style="width: 100%">
            <el-option label="ReAct" value="ReAct">
              <span>ReAct</span>
              <span style="color: var(--lumina-text-muted); font-size: 12px; margin-left: 10px">
                {{ t('agent.form.typeReactDesc') }}
              </span>
            </el-option>
            <el-option label="Simple" value="simple">
              <span>Simple</span>
              <span style="color: var(--lumina-text-muted); font-size: 12px; margin-left: 10px">
                {{ t('agent.form.typeSimpleDesc') }}
              </span>
            </el-option>
            <el-option label="Tool" value="tool">
              <span>Tool</span>
              <span style="color: var(--lumina-text-muted); font-size: 12px; margin-left: 10px">
                {{ t('agent.form.typeToolDesc') }}
              </span>
            </el-option>
            <el-option label="PlanAndExecute" value="PlanAndExecute">
              <span>PlanAndExecute</span>
              <span style="color: var(--lumina-text-muted); font-size: 12px; margin-left: 10px">
                {{ t('agent.form.typePlanDesc') }}
              </span>
            </el-option>
            <el-option label="External" value="External">
              <span>External</span>
              <span style="color: var(--lumina-text-muted); font-size: 12px; margin-left: 10px">
                {{ t('agent.form.typeExternalDesc') }}
              </span>
            </el-option>
          </el-select>
        </el-form-item>

        <el-form-item v-if="!isExternal" :label="t('agent.runtimePrompt')">
          <div class="prompt-preview" v-loading="promptLoading">
            <template v-if="currentPrompt">
              <div class="prompt-preview__header">
                <el-tag type="success" size="small">{{ t('agent.promptActive') }}</el-tag>
                <span>{{ currentPrompt.name }} v{{ currentPrompt.version }}</span>
              </div>
              <div class="prompt-preview__desc">
                {{ currentPrompt.description || t('agent.form.noDescription') }}
              </div>
              <el-input :model-value="currentPrompt.content" type="textarea" :rows="4" readonly />
            </template>
            <template v-else>
              <div class="prompt-preview__header">
                <el-tag type="info" size="small">{{ t('agent.promptFallback') }}</el-tag>
                <span>prompts/{{ promptName }}.txt</span>
              </div>
              <div class="prompt-preview__desc">
                {{ t('agent.form.promptNotFound', { name: promptName }) }}
              </div>
            </template>
          </div>
        </el-form-item>

        <el-form-item :label="t('agent.description')" prop="description">
          <el-input
            v-model="formData.description"
            type="textarea"
            :rows="3"
            :placeholder="t('agent.form.descriptionPlaceholder')"
          />
        </el-form-item>

        <template v-if="!isExternal || isPiRuntime">
        <el-divider content-position="left">{{ t('agent.form.llmConfig') }}</el-divider>

        <el-form-item :label="t('agent.form.provider')" prop="llmConfig.provider">
          <el-select
            v-model="formData.llmConfig.provider"
            :placeholder="t('agent.form.providerPlaceholder')"
            style="width: 100%"
          >
            <el-option :label="t('agent.form.providerOpenai')" value="openai" />
            <el-option v-if="!isPiRuntime" :label="t('agent.form.providerAnthropic')" value="anthropic" />
            <el-option v-if="!isPiRuntime" :label="t('agent.form.providerAzure')" value="azure" />
            <el-option :label="t('agent.form.providerQwen')" value="qwen" />
            <el-option :label="t('agent.form.providerZhipu')" value="zhipu" />
          </el-select>
        </el-form-item>

        <el-form-item :label="t('agent.form.modelName')" prop="llmConfig.modelName">
          <el-input
            v-model="formData.llmConfig.modelName"
            :placeholder="t('agent.form.modelNamePlaceholder')"
          />
        </el-form-item>

        <el-form-item :label="t('agent.form.apiKey')" prop="llmConfig.apiKey">
          <el-input
            v-model="formData.llmConfig.apiKey"
            type="password"
            :placeholder="isPiRuntime && hasExternalApiKey ? t('agent.form.apiKeyKeepTip', { masked: apiKeyMasked }) : t('agent.form.apiKeyPlaceholder')"
            show-password
          />
        </el-form-item>

        <el-form-item :label="t('agent.form.baseUrl')" prop="llmConfig.baseUrl">
          <el-input
            v-model="formData.llmConfig.baseUrl"
            :placeholder="t('agent.form.baseUrlPlaceholder')"
          />
        </el-form-item>

        <el-form-item :label="t('agent.form.temperature')" prop="llmConfig.temperature">
          <el-slider
            v-model="formData.llmConfig.temperature"
            :min="0"
            :max="2"
            :step="0.1"
            :marks="{ 0: t('agent.form.tempPrecise'), 1: t('agent.form.tempBalanced'), 2: t('agent.form.tempCreative') }"
            show-stops
          />
        </el-form-item>

        <el-form-item :label="t('agent.form.maxTokens')" prop="llmConfig.maxTokens">
          <el-input-number
            v-model="formData.llmConfig.maxTokens"
            :min="1"
            :max="128000"
            :step="1000"
            style="width: 100%"
          />
        </el-form-item>

        <el-form-item :label="t('agent.form.topP')">
          <el-slider
            v-model="formData.llmConfig.topP"
            :min="0"
            :max="1"
            :step="0.05"
            show-input
            :show-input-controls="false"
          />
        </el-form-item>

        <el-form-item :label="t('agent.form.frequencyPenalty')">
          <el-slider
            v-model="formData.llmConfig.frequencyPenalty"
            :min="-2"
            :max="2"
            :step="0.1"
            show-input
            :show-input-controls="false"
          />
        </el-form-item>

        <el-form-item :label="t('agent.form.presencePenalty')">
          <el-slider
            v-model="formData.llmConfig.presencePenalty"
            :min="-2"
            :max="2"
            :step="0.1"
            show-input
            :show-input-controls="false"
          />
        </el-form-item>

        </template>

        <template v-if="!isExternal">
        <!-- Provider Failover 配置 -->
        <el-divider content-position="left">{{ t('agent.form.failoverConfig') }}</el-divider>
        <div v-for="(fp, i) in formData.llmConfig.fallbackProviders" :key="i" class="fallback-row">
          <el-input v-model="fp.modelType" :placeholder="t('system.model.providerPlaceholder')" style="width: 140px" />
          <el-input v-model="fp.modelName" :placeholder="t('system.model.defaultModel')" style="width: 160px" />
          <el-input v-model="fp.apiKey" placeholder="API Key" style="width: 200px" type="password" show-password />
          <el-input v-model="fp.baseUrl" :placeholder="t('system.model.baseUrlPlaceholder')" style="flex: 1" />
          <el-button link type="danger" @click="formData.llmConfig.fallbackProviders.splice(i, 1)">
            <el-icon><Delete /></el-icon>
          </el-button>
        </div>
        <el-button text @click="addFallbackProvider">
          <el-icon><Plus /></el-icon> {{ t('agent.form.addFallback') }}
        </el-button>

        <el-divider content-position="left">{{ t('agent.form.toolConfig') }}</el-divider>

        <el-form-item :label="t('agent.form.availableTools')">
          <el-checkbox-group v-model="selectedTools">
            <el-checkbox
              v-for="tool in availableTools.filter(item => item.runtimes?.includes('NATIVE'))"
              :key="tool.name"
              :label="tool.name"
              :value="tool.name"
            >
              <div style="margin-left: 8px">
                <div>{{ tool.label }}</div>
                <div style="color: var(--lumina-text-muted); font-size: 12px">{{ tool.description }}</div>
              </div>
            </el-checkbox>
          </el-checkbox-group>
        </el-form-item>

        <el-divider content-position="left">{{ t('agent.form.knowledgeMount') }}</el-divider>

        <el-form-item :label="t('agent.form.linkedKnowledge')">
          <el-select
            v-model="selectedKbIds"
            multiple
            filterable
            :placeholder="t('common.pleaseSelect')"
            style="width: 100%"
          >
            <el-option
              v-for="kb in availableKbs"
              :key="kb.id"
              :label="kb.name"
              :value="kb.id"
            />
          </el-select>
          <div v-if="availableKbs.length === 0" class="form-tip">
            {{ t('agent.form.noKnowledge') }}
          </div>
        </el-form-item>

        </template>

        <!-- 外部 Agent 配置区：协议 / 端点 / 认证 / 凭据 -->
        <template v-else>
          <el-divider content-position="left">{{ t('agent.form.externalConfig') }}</el-divider>

          <el-form-item :label="t('agent.form.protocol')" prop="externalConfig.protocol">
            <el-select v-model="formData.externalConfig.protocol" style="width: 100%">
              <el-option :label="t('agent.form.protocolPiRuntime')" value="PI_RUNTIME" />
              <el-option label="A2A" value="A2A">
                <span>A2A</span>
                <span style="color: var(--lumina-text-muted); font-size: 12px; margin-left: 10px">
                  {{ t('agent.form.protocolA2aDesc') }}
                </span>
              </el-option>
              <el-option label="HTTP_JSON" value="HTTP_JSON">
                <span>HTTP_JSON</span>
                <span style="color: var(--lumina-text-muted); font-size: 12px; margin-left: 10px">
                  {{ t('agent.form.protocolHttpDesc') }}
                </span>
              </el-option>
            </el-select>
          </el-form-item>

          <template v-if="isPiRuntime">
            <el-form-item :label="t('agent.runtimePrompt')" prop="externalConfig.runtimePromptName">
              <div class="runtime-prompt-field">
                <el-select
                  v-model="formData.externalConfig.runtimePromptName"
                  filterable
                  :loading="runtimePromptsLoading"
                  :placeholder="t('agent.form.runtimePromptPlaceholder')"
                  :no-data-text="t('agent.form.runtimePromptEmpty')"
                >
                  <el-option
                    v-if="currentRuntimePromptUnavailable"
                    :label="t('agent.form.runtimePromptUnavailable', { name: formData.externalConfig.runtimePromptName })"
                    :value="formData.externalConfig.runtimePromptName"
                    disabled
                  />
                  <el-option v-for="name in runtimePromptNames" :key="name" :label="name" :value="name" />
                </el-select>
                <el-button v-if="runtimePromptsFailed" link type="primary" @click="loadRuntimePromptNames">
                  {{ t('agent.form.runtimePromptRetry') }}
                </el-button>
              </div>
            </el-form-item>
            <el-form-item :label="t('agent.form.availableTools')">
              <el-checkbox-group v-model="selectedTools">
                <el-checkbox
                  v-for="tool in availableTools.filter(item => item.runtimes?.includes('PI'))"
                  :key="tool.name"
                  :value="tool.name"
                >
                  {{ tool.label }}
                </el-checkbox>
              </el-checkbox-group>
            </el-form-item>
          </template>
          <template v-else>
          <el-form-item :label="t('agent.form.endpoint')" prop="externalConfig.endpoint">
            <el-input
              v-model="formData.externalConfig.endpoint"
              :placeholder="t('agent.form.endpointPlaceholder')"
            />
          </el-form-item>

          <el-form-item :label="t('agent.form.authStyle')" prop="externalConfig.authStyle">
            <el-select v-model="formData.externalConfig.authStyle" style="width: 100%">
              <el-option label="Bearer Token" value="BEARER" />
              <el-option label="X-API-Key Header" value="API_KEY_HEADER" />
              <el-option :label="t('agent.form.authNone')" value="NONE" />
            </el-select>
            <div v-if="formData.externalConfig.authStyle !== 'NONE'" class="form-tip">
              {{ t('agent.form.authTip') }}
            </div>
          </el-form-item>

          <el-form-item
            v-if="formData.externalConfig.authStyle !== 'NONE'"
            :label="t('agent.form.externalApiKey')"
          >
            <el-input
              v-model="formData.externalApiKey"
              type="password"
              show-password
              :placeholder="hasExternalApiKey ? apiKeyMasked : t('agent.form.externalApiKeyPlaceholder')"
            />
            <div v-if="hasExternalApiKey" class="form-tip">
              {{ t('agent.form.apiKeyKeepTip', { masked: apiKeyMasked }) }}
            </div>
          </el-form-item>

          <!-- HTTP_JSON 协议专属：method / bodyTemplate / responseTextPath / headers -->
          <template v-if="formData.externalConfig.protocol === 'HTTP_JSON'">
            <el-form-item :label="t('agent.form.preset')">
              <el-button text type="primary" @click="applyOpenaiPreset">
                {{ t('agent.form.presetOpenai') }}
              </el-button>
              <div class="form-tip">{{ t('agent.form.presetTip') }}</div>
            </el-form-item>

            <el-form-item :label="t('agent.form.httpMethod')">
              <el-radio-group v-model="formData.externalConfig.method">
                <el-radio-button value="POST">POST</el-radio-button>
                <el-radio-button value="GET">GET</el-radio-button>
              </el-radio-group>
              <div class="form-tip">{{ t('agent.form.httpMethodTip') }}</div>
            </el-form-item>

            <el-form-item
              v-if="formData.externalConfig.method === 'POST'"
              :label="t('agent.form.bodyTemplate')"
              prop="externalConfig.bodyTemplate"
            >
              <el-input
                v-model="formData.externalConfig.bodyTemplate"
                type="textarea"
                :rows="4"
                :placeholder="t('agent.form.bodyTemplatePlaceholder')"
              />
              <div class="form-tip">{{ t('agent.form.bodyTemplateTip') }}</div>
            </el-form-item>

            <el-form-item :label="t('agent.form.responseTextPath')">
              <el-input
                v-model="formData.externalConfig.responseTextPath"
                :placeholder="t('agent.form.responseTextPathPlaceholder')"
              />
              <div class="form-tip">{{ t('agent.form.responseTextPathTip') }}</div>
            </el-form-item>

            <el-form-item :label="t('agent.form.customHeaders')">
              <div v-for="(h, i) in formData.externalConfig.headers" :key="i" class="fallback-row">
                <el-input v-model="h.key" :placeholder="t('agent.form.headerKeyPlaceholder')" style="width: 180px" />
                <el-input v-model="h.value" :placeholder="t('agent.form.headerValuePlaceholder')" style="flex: 1" />
                <el-button link type="danger" @click="formData.externalConfig.headers.splice(i, 1)">
                  <el-icon><Delete /></el-icon>
                </el-button>
              </div>
              <el-button text @click="addExternalHeader">
                <el-icon><Plus /></el-icon> {{ t('agent.form.addHeader') }}
              </el-button>
              <div class="form-tip">{{ t('agent.form.headersTip') }}</div>
            </el-form-item>
          </template>

          <!-- A2A 协议专属：轮询参数 -->
          <template v-else>
            <el-form-item :label="t('agent.form.pollInterval')">
              <el-input-number
                v-model="formData.externalConfig.pollIntervalMs"
                :min="500"
                :max="30000"
                :step="500"
                style="width: 100%"
              />
            </el-form-item>
            <el-form-item :label="t('agent.form.pollTimeout')">
              <el-input-number
                v-model="formData.externalConfig.pollTimeoutSeconds"
                :min="5"
                :max="60"
                :step="5"
                style="width: 100%"
              />
              <div class="form-tip">{{ t('agent.form.pollTimeoutTip') }}</div>
            </el-form-item>
          </template>

          <el-form-item :label="t('agent.form.timeoutMs')">
            <el-input-number
              v-model="formData.externalConfig.timeoutMs"
              :min="1000"
              :max="120000"
              :step="1000"
              style="width: 100%"
            />
          </el-form-item>
          </template>
        </template>

        <el-divider content-position="left">{{ t('agent.form.advancedConfig') }}</el-divider>

        <el-form-item :label="t('agent.form.rateLimit')">
          <el-input-number
            v-model="formData.rateLimit"
            :min="0"
            :max="10000"
            :step="10"
            style="width: 100%"
          />
          <div class="form-tip">{{ t('agent.form.rateLimitTip') }}</div>
        </el-form-item>

        <el-form-item :label="t('agent.form.maxConcurrent')">
          <el-input-number
            v-model="formData.maxConcurrent"
            :min="0"
            :max="100"
            style="width: 100%"
          />
          <div class="form-tip">{{ t('agent.form.maxConcurrentTip') }}</div>
        </el-form-item>

        <el-form-item>
          <el-button type="primary" @click="handleSubmit" :loading="submitting">
            {{ isEdit ? t('agent.form.updateBtn') : t('agent.form.createBtn') }}
          </el-button>
          <el-button @click="handleBack">{{ t('common.cancel') }}</el-button>
        </el-form-item>
      </el-form>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref, onMounted, computed, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { Delete, Plus } from '@element-plus/icons-vue'
import { createAgent, updateAgent, getAgent } from '@/api/modules/agent'
import { getActivePrompt, listActivePromptNames, type PromptVO } from '@/api/modules/prompt'
import { getTools, type ToolDefinitionVO } from '@/api/modules/tools'
import { listKnowledgeBases } from '@/api/modules/knowledge-base'
import type { CreateAgentDTO, UpdateAgentDTO, ExternalAgentConfigDTO } from '@/types/api'
import PageHeader from '@/components/common/PageHeader.vue'

const route = useRoute()
const router = useRouter()
const { t } = useI18n()

const isEdit = computed(() => !!route.params.id)
const pageTitle = computed(() => (isEdit.value ? t('agent.edit') : t('agent.create')))
const agentId = computed(() => Number(route.params.id))

const loading = ref(false)
const submitting = ref(false)
const formRef = ref<FormInstance>()
const promptLoading = ref(false)
const currentPrompt = ref<PromptVO | null>(null)

const availableTools = ref<ToolDefinitionVO[]>([])

const selectedTools = ref<string[]>([])

// 表单数据
const formData = reactive({
  agentName: '',
  agentType: 'ReAct',
  description: '',
  llmConfig: {
    provider: 'openai',
    modelName: 'gpt-4',
    apiKey: '',
    baseUrl: '',
    temperature: 0.7,
    maxTokens: 4096,
    topP: 0.9,
    frequencyPenalty: 0,
    presencePenalty: 0,
    fallbackProviders: [] as Array<{ modelType: string; modelName: string; apiKey: string; baseUrl: string }>
  },
  tools: [] as string[],
  rateLimit: 0,
  maxConcurrent: 0,
  // 外部 Agent 配置（仅 agentType='External' 时提交）
  externalConfig: {
    protocol: 'HTTP_JSON',
    runtimePromptName: '',
    endpoint: '',
    method: 'POST',
    authStyle: 'BEARER',
    headers: [] as Array<{ key: string; value: string }>,
    bodyTemplate: '{"q": "{{task}}"}',
    responseTextPath: '',
    timeoutMs: 15000,
    pollIntervalMs: 2000,
    pollTimeoutSeconds: 60
  },
  externalApiKey: ''
})

const availableKbs = ref<Array<{ id: number; name: string }>>([])
const selectedKbIds = ref<number[]>([])

const promptName = computed(() => (isExternal.value ? '' : formData.agentType.toLowerCase()))

const isExternal = computed(() => formData.agentType === 'External')
const isPiRuntime = computed(() => isExternal.value && formData.externalConfig.protocol === 'PI_RUNTIME')
const hasExternalApiKey = ref(false)
const apiKeyMasked = ref('')
const runtimePromptNames = ref<string[]>([])
const runtimePromptsLoading = ref(false)
const runtimePromptsFailed = ref(false)
const runtimePromptsLoaded = ref(false)
const currentRuntimePromptUnavailable = computed(() => {
  const name = formData.externalConfig.runtimePromptName
  return runtimePromptsLoaded.value && name && !runtimePromptNames.value.includes(name)
})

async function loadRuntimePromptNames() {
  if (runtimePromptsLoading.value) return
  runtimePromptsLoading.value = true
  runtimePromptsFailed.value = false
  try {
    const { data } = await listActivePromptNames()
    runtimePromptNames.value = data
    runtimePromptsLoaded.value = true
  } catch {
    runtimePromptsFailed.value = true
  } finally {
    runtimePromptsLoading.value = false
  }
}

watch(isPiRuntime, enabled => {
  if (enabled) void loadRuntimePromptNames()
})

// headers 行（key/value）→ 提交时转为 Record
function toHeaderRows(map?: Record<string, string>) {
  return Object.entries(map || {}).map(([key, value]) => ({ key, value }))
}

function toHeaderMap(rows: Array<{ key: string; value: string }>) {
  const map: Record<string, string> = {}
  rows.filter((h) => h.key && h.key.trim()).forEach((h) => {
    map[h.key.trim()] = h.value
  })
  return map
}

const loadActivePrompt = async () => {
  if (!promptName.value) {
    currentPrompt.value = null
    return
  }
  promptLoading.value = true
  try {
    const res = await getActivePrompt(promptName.value)
    currentPrompt.value = res.data || null
  } catch {
    currentPrompt.value = null
  } finally {
    promptLoading.value = false
  }
}

const loadTools = async () => {
  try {
    const res = await getTools()
    availableTools.value = res.data || []
  } catch (error) {
    console.error(t('agent.form.loadToolsFail'), error)
    availableTools.value = []
  }
}

const formRules: FormRules = {
  agentName: [
    { required: true, message: () => t('agent.form.nameRequired'), trigger: 'blur' }
  ],
  agentType: [
    { required: true, message: () => t('agent.form.typeRequired'), trigger: 'change' }
  ],
  'llmConfig.provider': [
    { required: true, message: () => t('agent.form.providerRequired'), trigger: 'change' }
  ],
  'llmConfig.modelName': [
    { required: true, message: () => t('agent.form.modelNameRequired'), trigger: 'blur' }
  ],
  'llmConfig.apiKey': [
    { validator: (_rule, value, callback) => {
      if (value?.trim() || (isPiRuntime.value && hasExternalApiKey.value)) callback()
      else callback(new Error(t('agent.form.apiKeyRequired')))
    }, trigger: 'blur' }
  ],
  'llmConfig.baseUrl': [
    { validator: (_rule, value, callback) => {
      if (!isPiRuntime.value || value?.trim()) callback()
      else callback(new Error(t('agent.form.baseUrlPlaceholder')))
    }, trigger: 'blur' }
  ],
  'externalConfig.protocol': [
    { required: true, message: () => t('agent.form.protocolRequired'), trigger: 'change' }
  ],
  'externalConfig.runtimePromptName': [
    {
      required: true,
      validator: (_rule, value, callback) => {
        if (!value) callback(new Error(t('agent.form.runtimePromptRequired')))
        else if (runtimePromptsLoaded.value && !runtimePromptNames.value.includes(value)) {
          callback(new Error(t('agent.form.runtimePromptUnavailable', { name: value })))
        } else callback()
      },
      trigger: 'change'
    }
  ],
  'externalConfig.endpoint': [
    { required: true, message: () => t('agent.form.endpointRequired'), trigger: 'blur' }
  ],
  'externalConfig.bodyTemplate': [
    { required: true, message: () => t('agent.form.bodyTemplateRequired'), trigger: 'blur' }
  ]
}

// 加载 Agent 详情
const loadAgentDetail = async () => {
  if (!isEdit.value) return

  loading.value = true
  try {
    const res = await getAgent(agentId.value)
    const agent = res.data

    formData.agentName = agent.agentName
    formData.agentType = agent.agentType
    formData.description = agent.description || ''

    // 加载 LLM 配置
    if (agent.llmConfig) {
      const config = typeof agent.llmConfig === 'string' ? JSON.parse(agent.llmConfig) : agent.llmConfig
      Object.assign(formData.llmConfig, config, {
        provider: config.modelType ?? config.provider ?? formData.llmConfig.provider,
        apiKey: '',
      })
    }

    // 加载工具列表
    if (agent.tools) {
      selectedTools.value = agent.tools
      formData.tools = agent.tools
    }

    // 回填知识库挂载 / 限流 / 并发
    selectedKbIds.value = agent.knowledgeBaseIds || []
    formData.rateLimit = agent.rateLimit ?? 0
    formData.maxConcurrent = agent.maxConcurrent ?? 0

    // 回填外部 Agent 配置（externalConfig 为 JSON 字符串，不含凭据）
    hasExternalApiKey.value = !!agent.hasApiKey
    apiKeyMasked.value = agent.apiKeyMasked || ''
    if (agent.external && agent.externalConfig) {
      try {
        const cfg = JSON.parse(agent.externalConfig) as ExternalAgentConfigDTO
        formData.externalConfig.protocol = cfg.protocol || 'HTTP_JSON'
        formData.externalConfig.runtimePromptName = cfg.runtimePromptName || ''
        formData.externalConfig.endpoint = cfg.endpoint || ''
        formData.externalConfig.method = cfg.method || 'POST'
        formData.externalConfig.authStyle = cfg.authStyle || 'BEARER'
        formData.externalConfig.headers = toHeaderRows(cfg.headers)
        formData.externalConfig.bodyTemplate = cfg.bodyTemplate || ''
        formData.externalConfig.responseTextPath = cfg.responseTextPath || ''
        formData.externalConfig.timeoutMs = cfg.timeoutMs ?? 15000
        formData.externalConfig.pollIntervalMs = cfg.pollIntervalMs ?? 2000
        formData.externalConfig.pollTimeoutSeconds = cfg.pollTimeoutSeconds ?? 60
      } catch {
        console.error(t('agent.form.loadDetailFail'), 'externalConfig parse error')
      }
    }

  } catch (error) {
    console.error(t('agent.form.loadDetailFail'), error)
    ElMessage.error(t('agent.form.loadDetailFail'))
  } finally {
    loading.value = false
  }
}

// 提交表单
const handleSubmit = async () => {
  if (!formRef.value) return

  await formRef.value.validate(async (valid) => {
    if (valid) {
      submitting.value = true
      try {
        // 准备提交数据
        let submitData: any
        if (isPiRuntime.value) {
          submitData = {
            agentName: formData.agentName,
            agentType: formData.agentType,
            description: formData.description,
            tools: selectedTools.value,
            llmConfig: formData.llmConfig,
            externalConfig: {
              protocol: 'PI_RUNTIME',
              runtimePromptName: formData.externalConfig.runtimePromptName
            }
          }
        } else if (isExternal.value) {
          // 外部 Agent：不提交 llmConfig / tools / 知识库（后端 null 跳过更新）
          const externalConfig: ExternalAgentConfigDTO = {
            protocol: formData.externalConfig.protocol as ExternalAgentConfigDTO['protocol'],
            endpoint: formData.externalConfig.endpoint.trim(),
            method: formData.externalConfig.protocol === 'HTTP_JSON' ? formData.externalConfig.method : undefined,
            authStyle: formData.externalConfig.authStyle as ExternalAgentConfigDTO['authStyle'],
            headers: toHeaderMap(formData.externalConfig.headers),
            bodyTemplate: formData.externalConfig.protocol === 'HTTP_JSON' ? formData.externalConfig.bodyTemplate : undefined,
            responseTextPath: formData.externalConfig.protocol === 'HTTP_JSON' ? formData.externalConfig.responseTextPath || undefined : undefined,
            timeoutMs: formData.externalConfig.timeoutMs,
            pollIntervalMs: formData.externalConfig.protocol === 'A2A' ? formData.externalConfig.pollIntervalMs : undefined,
            pollTimeoutSeconds: formData.externalConfig.protocol === 'A2A' ? formData.externalConfig.pollTimeoutSeconds : undefined
          }
          submitData = {
            agentName: formData.agentName,
            agentType: formData.agentType,
            description: formData.description,
            rateLimit: formData.rateLimit,
            maxConcurrent: formData.maxConcurrent,
            externalConfig,
            // 凭据留空 = 保留原值（后端 blank 为 no-op）
            externalApiKey: formData.externalApiKey || undefined
          }
        } else {
          submitData = {
            agentName: formData.agentName,
            agentType: formData.agentType,
            description: formData.description,
            llmConfig: formData.llmConfig,
            tools: selectedTools.value,
            knowledgeBaseIds: selectedKbIds.value,
            rateLimit: formData.rateLimit,
            maxConcurrent: formData.maxConcurrent
          }
        }

        if (isEdit.value) {
          await updateAgent(agentId.value, submitData as UpdateAgentDTO)
          ElMessage.success(t('common.updateSuccess'))
        } else {
          await createAgent(submitData as CreateAgentDTO)
          ElMessage.success(t('common.createSuccess'))
        }

        // 跳转回列表页
        router.push('/agent')
      } catch (error) {
        console.error(isEdit.value ? t('agent.form.updateFail') : t('agent.form.createFail'), error)
        ElMessage.error(isEdit.value ? t('agent.form.updateFail') : t('agent.form.createFail'))
      } finally {
        submitting.value = false
      }
    }
  })
}

// 返回列表页
const handleBack = () => {
  router.push('/agent')
}

function addFallbackProvider() {
  formData.llmConfig.fallbackProviders.push({
    modelType: '', modelName: '', apiKey: '', baseUrl: ''
  })
}

function addExternalHeader() {
  formData.externalConfig.headers.push({ key: '', value: '' })
}

// OpenAI Chat Completions 预设：覆盖通用 HTTP/JSON 模板，后端无专用代码
function applyOpenaiPreset() {
  formData.externalConfig.method = 'POST'
  formData.externalConfig.authStyle = 'BEARER'
  if (!formData.externalConfig.endpoint.trim()) {
    formData.externalConfig.endpoint = 'https://api.openai.com/v1/chat/completions'
  }
  formData.externalConfig.bodyTemplate =
    '{"model": "gpt-4o-mini", "messages": [{"role": "user", "content": "{{task}}"}]}'
  formData.externalConfig.responseTextPath = 'choices[0].message.content'
}

const loadKnowledgeBases = async () => {
  try {
    const res = await listKnowledgeBases()
    availableKbs.value = (res.data || []).map((kb: any) => ({ id: kb.id, name: kb.name }))
  } catch {
    availableKbs.value = []
  }
}

onMounted(async () => {
  await loadTools()
  await loadKnowledgeBases()
  await loadAgentDetail()
  await loadActivePrompt()
})

watch(() => formData.agentType, () => {
  // 外部 Agent 无运行时 Prompt
  if (!isExternal.value) {
    loadActivePrompt()
  } else {
    currentPrompt.value = null
  }
})
</script>

<style scoped lang="scss">
.agent-form-page {
  .runtime-prompt-field {
    width: 100%;
  }
  .form-tip {
    font-size: 12px;
    color: var(--lumina-text-muted);
    margin-top: 4px;
  }
  .fallback-row {
    display: flex;
    align-items: center;
    gap: 8px;
    margin-bottom: 8px;
  }
  max-width: 1000px;
  margin: 0 auto;

  :deep(.el-checkbox) {
    display: flex;
    align-items: flex-start;
    margin-bottom: 12px;
    white-space: normal;

    .el-checkbox__label {
      width: 100%;
    }
  }

  :deep(.el-divider) {
    margin: 30px 0 20px;

    .el-divider__text {
      font-weight: 500;
      color: var(--lumina-primary);
    }
  }

  :deep(.el-slider__marks-text) {
    font-size: 12px;
  }

  .prompt-preview {
    width: 100%;
    padding: 12px;
    border: 1px solid var(--lumina-border);
    border-radius: var(--lumina-radius-sm);
    background: var(--lumina-bg-input);

    &__header {
      display: flex;
      align-items: center;
      gap: 8px;
      margin-bottom: 8px;
      font-weight: 500;
    }

    &__desc {
      margin-bottom: 10px;
      color: var(--lumina-text-secondary);
      font-size: 13px;
    }
  }
}

@media (max-width: 768px) {
  :deep(.el-col) {
    max-width: 100%;
    flex: 0 0 100%;
  }
  :deep(.el-form--inline .el-form-item) {
    display: block;
    margin-right: 0;
  }
  :deep(.el-table) {
    font-size: 12px;
  }
}
</style>
