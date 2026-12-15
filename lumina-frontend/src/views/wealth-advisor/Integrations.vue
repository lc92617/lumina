<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  listIntegrations,
  createIntegration,
  updateIntegration,
  toggleIntegration,
  deleteIntegration,
  importIntegrations,
  testIntegration,
  type AgentIntegration,
  type IntegrationUpsertPayload,
  type IntegrationTestResult,
} from '@/api/modules/wealth-advisor'

/** 表单状态（http 与 mcp 字段并集） */
interface FormState {
  name: string
  type: 'http' | 'mcp'
  label: string
  description: string
  enabled: boolean
  // http
  endpoint: string
  method: 'POST' | 'GET'
  parametersJson: string
  defaultsJson: string
  // mcp
  url: string
  headersJson: string
  command: string
  argsJson: string
  envJson: string
}

const EMPTY_FORM: FormState = {
  name: '',
  type: 'mcp',
  label: '',
  description: '',
  enabled: true,
  endpoint: '',
  method: 'POST',
  parametersJson: '',
  defaultsJson: '',
  url: '',
  headersJson: '',
  command: '',
  argsJson: '',
  envJson: '',
}

/** 安全解析 JSON（失败返回 null） */
function tryParseJson(text: string): Record<string, unknown> | null {
  const t = text.trim()
  if (!t) return {}
  try {
    const v = JSON.parse(t)
    return typeof v === 'object' && v !== null && !Array.isArray(v) ? (v as Record<string, unknown>) : null
  } catch {
    return null
  }
}

/** 从集成条目填充表单 */
function formFromIntegration(it: AgentIntegration): FormState {
  const cfg = it.config ?? {}
  return {
    name: it.name,
    type: it.type,
    label: it.label ?? '',
    description: it.description ?? '',
    enabled: it.enabled,
    endpoint: String(cfg.endpoint ?? ''),
    method: String(cfg.method ?? 'POST').toUpperCase() === 'GET' ? 'GET' : 'POST',
    parametersJson: cfg.parameters ? JSON.stringify(cfg.parameters, null, 2) : '',
    defaultsJson: cfg.defaults ? JSON.stringify(cfg.defaults, null, 2) : '',
    url: String(cfg.url ?? ''),
    headersJson: cfg.headers ? JSON.stringify(cfg.headers, null, 2) : '',
    command: String(cfg.command ?? ''),
    argsJson: Array.isArray(cfg.args) ? JSON.stringify(cfg.args, null, 2) : '',
    envJson: cfg.env ? JSON.stringify(cfg.env, null, 2) : '',
  }
}

/** 表单 → 提交载荷（JSON 字段校验失败时返回错误信息） */
function formToPayload(f: FormState): { payload: IntegrationUpsertPayload } | { error: string } {
  if (!f.name.trim()) return { error: '请填写集成名称' }
  if (!/^[a-zA-Z0-9_-]{1,64}$/.test(f.name.trim())) {
    return { error: '集成名称仅允许字母/数字/连字符/下划线' }
  }

  const config: Record<string, unknown> = {}
  if (f.type === 'http') {
    if (!f.endpoint.trim().startsWith('/')) return { error: 'HTTP 工具必须配置以 / 开头的端点路径' }
    config.endpoint = f.endpoint.trim()
    config.method = f.method
    if (f.parametersJson.trim()) {
      const params = tryParseJson(f.parametersJson)
      if (!params) return { error: '参数 Schema 不是合法的 JSON 对象' }
      config.parameters = params
    }
    if (f.defaultsJson.trim()) {
      const defaults = tryParseJson(f.defaultsJson)
      if (!defaults) return { error: '参数默认值不是合法的 JSON 对象' }
      config.defaults = defaults
    }
  } else {
    if (!f.url.trim() && !f.command.trim()) return { error: 'MCP 集成必须填写 URL 或启动命令' }
    if (f.url.trim()) {
      if (!/^https?:\/\//.test(f.url.trim())) return { error: 'MCP URL 必须以 http:// 或 https:// 开头' }
      config.url = f.url.trim()
    }
    if (f.command.trim()) config.command = f.command.trim()
    if (f.headersJson.trim()) {
      const headers = tryParseJson(f.headersJson)
      if (!headers) return { error: '请求头不是合法的 JSON 对象' }
      config.headers = headers
    }
    if (f.argsJson.trim()) {
      try {
        const args = JSON.parse(f.argsJson)
        if (!Array.isArray(args)) return { error: '命令参数必须是 JSON 字符串数组' }
        config.args = args
      } catch {
        return { error: '命令参数不是合法的 JSON 数组' }
      }
    }
    if (f.envJson.trim()) {
      const env = tryParseJson(f.envJson)
      if (!env) return { error: '环境变量不是合法的 JSON 对象' }
      config.env = env
    }
  }

  return {
    payload: {
      name: f.name.trim(),
      type: f.type,
      label: f.label.trim() || f.name.trim(),
      description: f.description.trim() || null,
      enabled: f.enabled,
      config,
    },
  }
}

/**
 * 智能体集成管理面板
 *
 * 方案 C：后端统一注册中心（agent_integrations 表）
 * - HTTP 工具：声明式配置（端点 + 参数 Schema）
 * - MCP Server：标准 mcpServers 格式（url/headers 或 command/args/env）
 * - 配置变更对新会话立即生效，进行中的会话不受影响
 */
defineEmits(['close'])
const list = ref<AgentIntegration[]>([]),
  busy = ref(false),
  error = ref('')
const mode = ref<'list' | 'edit' | 'add' | 'import'>('list')
const form = ref({ ...EMPTY_FORM }),
  json = ref(''),
  overwrite = ref(false)
const tests = ref<Record<string, IntegrationTestResult>>({})
async function run(action?: () => Promise<void>) {
  if (busy.value) return
  error.value = ''
  busy.value = true
  try {
    if (action) await action()
    mode.value = 'list'
    list.value = await listIntegrations()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '操作失败'
  } finally {
    busy.value = false
  }
}
onMounted(() => run())
async function remove(it: AgentIntegration) {
  if (await ElMessageBox.confirm('确定删除 ' + it.name + '？').catch(() => false))
    void run(() => deleteIntegration(it.name))
}
function save() {
  void run(async () => {
    if (mode.value === 'import') {
      const parsed = tryParseJson(json.value)
      if (!parsed) throw Error('请输入 JSON 对象')
      const servers = parsed.mcpServers ?? parsed
      if (typeof servers !== 'object' || Array.isArray(servers)) throw Error('mcpServers 格式错误')
      const result = await importIntegrations(servers as Record<string, unknown>, overwrite.value)
      ElMessage({
        type: result.errors.length ? 'warning' : 'success',
        message:
          '导入 ' +
          result.imported.length +
          '，跳过 ' +
          result.skipped.length +
          ' ' +
          result.errors.join('，'),
      })
      json.value = ''
      overwrite.value = false
    } else {
      const data = formToPayload(form.value)
      if ('error' in data) throw Error(data.error)
      if (mode.value === 'edit') await updateIntegration(data.payload.name, data.payload)
      else await createIntegration(data.payload)
      delete tests.value[data.payload.name]
      ElMessage.success('已保存，新会话生效')
    }
  })
}
</script>
<template>
  <el-drawer :model-value="true" size="min(620px,100%)" title="智能体集成管理" @close="$emit('close')">
    <div v-loading="busy">
      <el-alert v-if="error" type="error" :title="error" :closable="false" />
      <template v-if="mode === 'list'">
        <el-button
          type="primary"
          @click="
            () => {
              form = { ...EMPTY_FORM }
              mode = 'add'
            }
          "
          >新增集成</el-button
        >
        <el-button @click="mode = 'import'">导入 MCP</el-button>
        <el-button @click="run()">刷新</el-button>
        <el-empty v-if="!busy && !list.length" description="暂无集成" />
        <article v-for="it in list" :key="it.name">
          <h3>
            {{ it.label }} · {{ it.type }}
            <el-switch
              :model-value="it.enabled"
              @change="run(() => toggleIntegration(it.name, !it.enabled))"
            />
          </h3>
          <p>{{ it.name }} · {{ it.description }}</p>
          <el-button
            link
            type="primary"
            @click="
              () => {
                form = formFromIntegration(it)
                mode = 'edit'
              }
            "
            >编辑</el-button
          >
          <el-button
            link
            @click="
              run(async () => {
                tests[it.name] = await testIntegration(it.name, it.type, it.config)
              })
            "
            >连接测试</el-button
          >
          <el-button link type="danger" @click="remove(it)">删除</el-button>
          <p v-if="tests[it.name]">
            {{
              tests[it.name].ok ? '连接成功 · ' + tests[it.name].toolCount + ' 个工具' : tests[it.name].error
            }}
          </p>
          <p v-else>{{ it.last_test_status }} {{ it.last_test_message }}</p>
          <div v-for="tool in tests[it.name]?.tools" :key="tool.name">
            {{ tool.name }} · {{ tool.description }}
          </div>
        </article></template
      >
      <template v-else-if="mode === 'import'">
        <el-input v-model="json" type="textarea" :rows="12" placeholder="粘贴 mcpServers JSON" />
        <el-checkbox v-model="overwrite">覆盖同名集成</el-checkbox>
      </template>
      <el-form v-else label-position="top">
        <el-form-item label="名称"><el-input v-model="form.name" :disabled="mode === 'edit'" /></el-form-item>
        <el-form-item label="显示名"><el-input v-model="form.label" /></el-form-item>
        <el-form-item label="说明"><el-input v-model="form.description" /></el-form-item>
        <el-switch v-model="form.enabled" active-text="启用" />
        <el-radio-group v-model="form.type" :disabled="mode === 'edit'"
          ><el-radio value="mcp">MCP</el-radio><el-radio value="http">HTTP</el-radio></el-radio-group
        >
        <template v-if="form.type === 'http'">
          <el-form-item label="端点"><el-input v-model="form.endpoint" /></el-form-item>
          <el-radio-group v-model="form.method"
            ><el-radio value="POST">POST</el-radio><el-radio value="GET">GET</el-radio></el-radio-group
          >
          <el-form-item label="参数 Schema"
            ><el-input v-model="form.parametersJson" type="textarea"
          /></el-form-item>
          <el-form-item label="默认值 JSON"
            ><el-input v-model="form.defaultsJson" type="textarea"
          /></el-form-item>
        </template>
        <template v-else>
          <el-form-item label="URL"><el-input v-model="form.url" /></el-form-item>
          <el-form-item label="请求头 JSON"
            ><el-input v-model="form.headersJson" type="textarea"
          /></el-form-item>
          <el-form-item label="启动命令"><el-input v-model="form.command" /></el-form-item>
          <el-form-item label="参数 JSON 数组"
            ><el-input v-model="form.argsJson" type="textarea"
          /></el-form-item>
          <el-form-item label="环境变量 JSON"
            ><el-input v-model="form.envJson" type="textarea"
          /></el-form-item> </template
      ></el-form>
    </div>
    <template #footer
      ><template v-if="mode !== 'list'"
        ><el-button
          @click="
            () => {
              mode = 'list'
              error = ''
            }
          "
          >取消</el-button
        ><el-button type="primary" :loading="busy" @click="save">{{
          mode === 'import' ? '导入' : '保存'
        }}</el-button></template
      ></template
    >
  </el-drawer>
</template>
<style scoped>
article {
  padding: 16px 0;
  border-bottom: 1px solid var(--lumina-border);
  overflow-wrap: anywhere;
}
p {
  margin: 8px 0;
  color: var(--lumina-text-secondary);
}
.el-radio-group {
  display: flex;
  margin: 12px 0;
}
</style>
