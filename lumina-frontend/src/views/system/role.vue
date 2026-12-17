<template>
  <div class="system-role-page">
    <PageHeader :title="t('system.role.title')" />

    <LumTablePanel
      :search-model="queryForm"
      :data="tableData"
      :loading="loading"
      :pagination="pagination"
      :search-fields="searchFields"
      @search="search"
      @reset="handleReset"
      @page-change="handlePageChange"
      @size-change="handleSizeChange"
    >
      <template #toolbar-left>
        <el-button type="primary" v-permission="'role:create'" @click="handleCreate">
          <el-icon><Plus /></el-icon>
          {{ t('common.create') }}
        </el-button>
      </template>

      <el-table-column prop="roleId" label="ID" width="80" />
        <el-table-column prop="roleName" :label="t('system.role.roleName')" width="200" />
        <el-table-column prop="roleCode" :label="t('system.role.roleCode')" width="200" />
        <el-table-column prop="description" :label="t('common.description')" show-overflow-tooltip />
        <el-table-column prop="status" :label="t('common.status')" width="100">
          <template #default="{ row }">
            <el-tag :type="row.status === 1 ? 'success' : 'info'">
              {{ row.status === 1 ? t('common.enable') : t('common.disable') }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="createTime" :label="t('common.createTime')" width="180" />
        <el-table-column :label="t('common.actions')" width="200" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" v-permission="'role:update'" @click="handleEdit(row)">
              {{ t('common.edit') }}
            </el-button>
            <el-button link type="primary" v-permission="'system:role:assign'" @click="handleAssignPermissions(row)">
              {{ t('system.role.assignPermissions') }}
            </el-button>
            <el-dropdown trigger="click" @command="(cmd: string) => handleRowCommand(cmd, row)">
              <el-button link>{{ t('common.more') }}</el-button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item v-permission="'role:status'" command="status">
                    {{ row.status === 1 ? t('common.disable') : t('common.enable') }}
                  </el-dropdown-item>
                  <el-dropdown-item v-permission="'role:delete'" command="delete" divided>{{ t('common.delete') }}</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </template>
        </el-table-column>
    </LumTablePanel>

    <!-- 创建/编辑角色对话框 -->
    <el-dialog
      v-model="dialogVisible"
      :title="dialogTitle"
      width="600px"
      @close="handleDialogClose"
    >
      <el-form :model="formData" :rules="formRules" ref="formRef" label-width="100px">
        <el-form-item :label="t('system.role.roleName')" prop="roleName">
          <el-input v-model="formData.roleName" :placeholder="t('system.role.roleNamePlaceholder')" />
        </el-form-item>
        <el-form-item :label="t('system.role.roleCode')" prop="roleCode">
          <el-input
            v-model="formData.roleCode"
            :placeholder="t('system.role.roleCodePlaceholder')"
            :disabled="isEdit"
          />
        </el-form-item>
        <el-form-item :label="t('common.description')" prop="description">
          <el-input
            v-model="formData.description"
            type="textarea"
            :rows="3"
            :placeholder="t('system.role.descriptionPlaceholder')"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="submitting" @click="handleSubmit">{{ t('common.ok') }}</el-button>
      </template>
    </el-dialog>

    <!-- 分配权限对话框 -->
    <el-dialog
      v-model="permissionDialogVisible"
      :title="t('system.role.assignPermissions')"
      width="600px"
      :close-on-click-modal="!savingPermissions"
      :close-on-press-escape="!savingPermissions"
      :show-close="!savingPermissions"
    >
      <el-form label-width="100px">
        <el-form-item :label="t('system.role.role')">
          <span>{{ currentRole?.roleName }}</span>
        </el-form-item>
        <el-form-item :label="t('system.role.permissions')">
          <span v-if="permissionState === 'loading'" role="status">{{ t('common.loading') }}</span>
          <template v-else-if="permissionState === 'error'">
            <span role="alert">{{ t('common.loadFailed') }}</span>
            <el-button link type="primary" @click="loadRolePermissions">{{ t('common.refresh') }}</el-button>
          </template>
          <el-tree
            v-else
            ref="permissionTreeRef"
            class="permission-tree"
            :data="permissionTree"
            :props="treeProps"
            :empty-text="t('common.noData')"
            show-checkbox
            check-strictly
            node-key="permissionId"
            :default-checked-keys="checkedPermissions"
            :default-expanded-keys="checkedPermissions"
            :expand-on-click-node="false"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button :disabled="savingPermissions" @click="permissionDialogVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button
          type="primary"
          :loading="savingPermissions"
          :disabled="permissionState !== 'ready'"
          @click="handleAssignPermissionsSubmit"
        >
          {{ t('common.ok') }}
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">

defineOptions({ name: 'SystemRole' })
import { reactive, ref, computed, onMounted, nextTick } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox, type FormInstance, type FormRules, type TreeInstance } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'
import {
  getRoleList,
  getRoleById,
  createRole,
  updateRole,
  deleteRole,
  assignPermissions,
  updateRoleStatus
} from '@/api/modules/system-role'
import { getPermissionTree } from '@/api/modules/system-permission'
import { useTable } from '@/composables/useTable'
import type { RoleVO, CreateRoleDTO, UpdateRoleDTO, QueryRoleDTO, PermissionVO } from '@/types/api'
import { PageHeader, LumTablePanel, type SearchField } from '@/components/common'

const { t } = useI18n()

const queryForm = reactive<QueryRoleDTO>({
  roleName: '',
  roleCode: '',
  status: undefined
})

const searchFields = computed<SearchField[]>(() => [
  { prop: 'roleName', label: t('system.role.roleName'), type: 'input', placeholder: t('system.role.roleNamePlaceholder') },
  { prop: 'roleCode', label: t('system.role.roleCode'), type: 'input', placeholder: t('system.role.roleCodePlaceholder') },
  {
    prop: 'status',
    label: t('common.status'),
    type: 'select',
    placeholder: t('common.pleaseSelect'),
    options: [
      { label: t('common.enable'), value: 1 },
      { label: t('common.disable'), value: 0 }
    ]
  }
])

const { loading, tableData, pagination, loadData, search, handlePageChange, handleSizeChange } = useTable<RoleVO>(
  (params) => getRoleList({ ...queryForm, ...params })
)

// 对话框相关
const dialogVisible = ref(false)
const dialogTitle = ref('')
const isEdit = ref(false)
const editingRoleId = ref<number | null>(null)
const formRef = ref<FormInstance>()
const submitting = ref(false)
const formData = reactive<CreateRoleDTO & { description?: string }>({
  roleName: '',
  roleCode: '',
  description: ''
})

const formRules: FormRules = {
  roleName: [
    { required: true, message: t('system.role.roleNameRequired'), trigger: 'blur' }
  ],
  roleCode: [
    { required: true, message: t('system.role.roleCodeRequired'), trigger: 'blur' },
    { pattern: /^[a-zA-Z0-9_-]+$/, message: t('system.role.roleCodePattern'), trigger: 'blur' }
  ]
}

// 权限相关
const permissionDialogVisible = ref(false)
const currentRole = ref<RoleVO | null>(null)
type PermissionTreeNode = Pick<PermissionVO, 'permissionId' | 'permissionName'> & {
  children?: PermissionTreeNode[]
}

const permissionTree = ref<PermissionTreeNode[]>([])
const permissionTreeRef = ref<TreeInstance>()
const checkedPermissions = ref<number[]>([])
const permissionState = ref<'loading' | 'ready' | 'error'>('loading')
const savingPermissions = ref(false)
const treeProps = {
  children: 'children',
  label: 'permissionName',
  disabled: () => savingPermissions.value
}

const loadRolePermissions = async () => {
  if (!currentRole.value) return
  permissionState.value = 'loading'
  const target = currentRole.value
  try {
    const [tree, role] = await Promise.all([
      getPermissionTree(),
      getRoleById(target.roleId)
    ])
    if (currentRole.value !== target) return
    const assigned = role.data.permissions ?? []
    const treeIds = new Set<number>()
    const collectIds = (nodes: PermissionTreeNode[]) => {
      for (const node of nodes) {
        treeIds.add(node.permissionId)
        if (node.children) collectIds(node.children)
      }
    }
    collectIds(tree.data)
    permissionTree.value = [...tree.data, ...assigned.filter(item => !treeIds.has(item.permissionId))]
    checkedPermissions.value = assigned.map(item => item.permissionId)
    permissionState.value = 'ready'
  } catch {
    if (currentRole.value === target) permissionState.value = 'error'
  }
}

// 重置查询表单
const handleReset = () => {
  queryForm.roleName = ''
  queryForm.roleCode = ''
  queryForm.status = undefined
  search()
}

// 创建角色
const handleCreate = () => {
  dialogTitle.value = t('system.role.create')
  isEdit.value = false
  dialogVisible.value = true
  nextTick(() => formRef.value?.clearValidate())
}

// 编辑角色
const handleEdit = (row: RoleVO) => {
  dialogTitle.value = t('system.role.edit')
  isEdit.value = true
  editingRoleId.value = row.roleId
  formData.roleName = row.roleName
  formData.roleCode = row.roleCode
  formData.description = row.description || ''
  dialogVisible.value = true
  nextTick(() => formRef.value?.clearValidate())
}

// 提交表单
const handleSubmit = async () => {
  if (!formRef.value) return
  await formRef.value.validate(async (valid) => {
    if (valid) {
      submitting.value = true
      try {
        if (isEdit.value && editingRoleId.value) {
          const updateData: UpdateRoleDTO = {
            roleName: formData.roleName,
            description: formData.description
          }
          await updateRole(editingRoleId.value, updateData)
          ElMessage.success(t('common.updateSuccess'))
        } else {
          await createRole(formData as CreateRoleDTO)
          ElMessage.success(t('common.createSuccess'))
        }
        dialogVisible.value = false
        loadData()
      } catch (error) {
        console.error('操作失败:', error)
      } finally {
        submitting.value = false
      }
    }
  })
}

// 关闭对话框
const handleDialogClose = () => {
  formRef.value?.resetFields()
  editingRoleId.value = null
  Object.assign(formData, {
    roleName: '',
    roleCode: '',
    description: ''
  })
}

// 分配权限
const handleAssignPermissions = (row: RoleVO) => {
  if (savingPermissions.value) return
  currentRole.value = { ...row }
  permissionDialogVisible.value = true
  void loadRolePermissions()
}

// 提交权限分配
const handleAssignPermissionsSubmit = async () => {
  if (!currentRole.value || !permissionTreeRef.value || permissionState.value !== 'ready' || savingPermissions.value) return
  savingPermissions.value = true
  try {
    const permissionIds = permissionTreeRef.value.getCheckedKeys() as number[]
    await assignPermissions(currentRole.value.roleId, permissionIds)
    ElMessage.success(t('system.role.assignPermissionsSuccess'))
    permissionDialogVisible.value = false
    loadData()
  } catch (error) {
    console.error('权限分配失败:', error)
  } finally {
    savingPermissions.value = false
  }
}

// 切换角色状态
const handleToggleStatus = async (row: RoleVO) => {
  const action = row.status === 1 ? t('common.disable') : t('common.enable')
  try {
    await ElMessageBox.confirm(
      t('system.role.toggleStatusConfirm', { action, name: row.roleName }),
      t('common.tip'),
      { type: 'warning' }
    )
  } catch {
    return // 用户取消
  }
  try {
    const newStatus = row.status === 1 ? 0 : 1
    await updateRoleStatus(row.roleId, newStatus)
    ElMessage.success(row.status === 1 ? t('common.disableSuccess') : t('common.enableSuccess'))
    loadData()
  } catch {
    // 拦截器已弹错
  }
}

// 删除角色
const handleDelete = async (row: RoleVO) => {
  try {
    await ElMessageBox.confirm(
      t('system.role.deleteConfirm', { name: row.roleName }),
      t('common.tip'),
      { type: 'warning' }
    )
  } catch {
    return // 用户取消
  }
  try {
    await deleteRole(row.roleId)
    ElMessage.success(t('common.deleteSuccess'))
    loadData()
  } catch {
    // 拦截器已弹错
  }
}

function handleRowCommand(cmd: string, row: RoleVO) {
  if (cmd === 'status') handleToggleStatus(row)
  else if (cmd === 'delete') handleDelete(row)
}

onMounted(() => {
  loadData()
})
</script>

<style scoped lang="scss">
.permission-tree {
  width: 100%;
  max-height: 48vh;
  overflow: auto;
  padding: var(--lumina-spacing-sm);
  border: 1px solid var(--lumina-border);
  border-radius: var(--lumina-radius-md);
}

.system-role-page {
  :deep(.el-pagination) {
    display: flex;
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
