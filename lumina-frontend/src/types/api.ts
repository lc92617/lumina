/**
 * API 类型定义
 * 与后端接口保持一致
 */

/**
 * 统一响应格式
 */
export interface R<T> {
  code: number
  msg: string
  data: T
  timestamp: number
}

/**
 * 分页结果
 */
export interface PageResult<T> {
  list: T[]
  total: number
  pageNum: number
  pageSize: number
  pages: number
}

/**
 * Agent 相关类型
 */
export interface LlmConfig {
  provider: string
  modelName: string
  apiKey?: string
  baseUrl?: string
  temperature?: number
  maxTokens?: number
  topP?: number
  frequencyPenalty?: number
  presencePenalty?: number
}

/**
 * 外部 Agent 调用配置（与后端 ExternalAgentConfigDTO 对齐，不含凭据）
 */
export interface ExternalAgentConfigDTO {
  protocol: 'A2A' | 'HTTP_JSON' | 'PI_RUNTIME'
  endpoint?: string
  runtimeProviderId?: number
  runtimePromptName?: string
  method?: string
  authStyle?: 'BEARER' | 'API_KEY_HEADER' | 'NONE'
  headers?: Record<string, string>
  bodyTemplate?: string
  responseTextPath?: string
  timeoutMs?: number
  pollIntervalMs?: number
  pollTimeoutSeconds?: number
}

/**
 * 外部 Agent 连通性测试结果
 */
export interface ExternalTestVO {
  success: boolean
  status?: number | null
  latencyMs?: number | null
  preview?: string
  error?: string
}

/**
 * 外部 Agent 能力卡片（A2A 发现结果）
 */
export interface ExternalAgentCardVO {
  name?: string
  description?: string
  url?: string
  skills?: Array<{ name?: string; description?: string }>
}

export interface AgentVO {
  agentId: number
  agentName: string
  agentType: string
  description?: string
  llmConfig?: LlmConfig
  tools?: string[]
  knowledgeBaseIds?: number[]
  rateLimit?: number
  maxConcurrent?: number
  status: number
  createTime: string
  updateTime: string
  /** 是否外部 Agent */
  external?: boolean
  /** 外部配置 JSON 字符串（不含凭据） */
  externalConfig?: string
  /** 是否已配置访问凭据 */
  hasApiKey?: boolean
  /** 凭据掩码（不回显明文） */
  apiKeyMasked?: string
}

export interface CreateAgentDTO {
  agentName: string
  agentType: string
  description?: string
  llmConfig?: LlmConfig
  tools?: string[]
  knowledgeBaseIds?: number[]
  rateLimit?: number
  maxConcurrent?: number
  /** 外部 Agent 配置（仅 agentType='External' 时使用） */
  externalConfig?: ExternalAgentConfigDTO
  /** 外部 Agent 访问凭据（明文入参，服务端加密存储；留空表示保留原值） */
  externalApiKey?: string
}

export interface UpdateAgentDTO {
  agentName?: string
  agentType?: string
  description?: string
  llmConfig?: LlmConfig
  tools?: string[]
  status?: number
  externalConfig?: ExternalAgentConfigDTO
  externalApiKey?: string
}

export interface QueryAgentDTO {
  agentName?: string
  agentType?: string
  pageNum?: number
  pageSize?: number
}

/**
 * 用户相关类型
 */
export interface UserInfo {
  userId: number
  username: string
  nickname?: string
  email?: string
  avatar?: string
  roles?: string[]
  permissions?: string[]
}

export interface LoginDTO {
  tenantId?: number
  username: string
  password: string
}

export interface LoginVO extends UserInfo {
  token: string
}

export interface UserVO {
  userId: number
  username: string
  nickname?: string
  email?: string
  phone?: string
  avatar?: string
  status: number
  tenantId?: number
  tenantName?: string
  roles?: RoleVO[]
  createTime: string
  updateTime: string
}

export interface CreateUserDTO {
  username: string
  password: string
  nickname?: string
  email?: string
  phone?: string
  roleIds?: number[]
}

export interface UpdateUserDTO {
  nickname?: string
  email?: string
  phone?: string
  status?: number
  roleIds?: number[]
}

export interface QueryUserDTO {
  username?: string
  nickname?: string
  email?: string
  status?: number
  pageNum?: number
  pageSize?: number
}

export interface ResetPasswordDTO {
  userId: number
  newPassword: string
}

/**
 * 角色相关类型
 */
export interface RoleVO {
  roleId: number
  roleName: string
  roleCode: string
  description?: string
  status: number
  permissions?: PermissionVO[]
  createTime: string
  updateTime: string
}

export interface CreateRoleDTO {
  roleName: string
  roleCode: string
  description?: string
  permissionIds?: number[]
}

export interface UpdateRoleDTO {
  roleName?: string
  description?: string
  status?: number
  permissionIds?: number[]
}

export interface QueryRoleDTO {
  roleName?: string
  roleCode?: string
  status?: number
  pageNum?: number
  pageSize?: number
}

/**
 * 权限相关类型
 */
export type PermissionModuleCode = 'lumina' | 'ai-wealth-advisor-agent'

export interface PermissionVO {
  moduleCode: PermissionModuleCode
  path?: string
  permissionId: number
  permissionName: string
  permissionCode: string
  resourcePath: string
  type?: number
  icon?: string
  sortOrder?: number
  status?: number
  description?: string
  parentId?: number
  children?: PermissionVO[]
  createTime: string
  updateTime: string
}

export interface CreatePermissionDTO {
  permissionName: string
  permissionCode: string
  moduleCode: PermissionModuleCode
  permissionType: number
  path?: string
  parentId: number
}

export interface UpdatePermissionDTO {
  permissionName?: string
  moduleCode?: PermissionModuleCode
  path?: string
}

export interface QueryPermissionDTO {
  permissionName?: string
  permissionCode?: string
  resourcePath?: string
  parentId?: number
}

/**
 * 租户相关类型
 */
export interface TenantVO {
  tenantId: number
  tenantName: string
  tenantCode: string
  contact?: string
  phone?: string
  email?: string
  status: number
  createTime: string
  updateTime: string
}

export interface CreateTenantDTO {
  tenantName: string
  tenantCode: string
  contact?: string
  phone?: string
  email?: string
}

export interface UpdateTenantDTO {
  tenantName?: string
  contact?: string
  phone?: string
  email?: string
  status?: number
}

export interface QueryTenantDTO {
  tenantName?: string
  tenantCode?: string
  status?: number
  pageNum?: number
  pageSize?: number
}
