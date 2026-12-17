import { DOMWrapper, flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import ElementPlus from 'element-plus'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import RolePage from '../role.vue'
import UserPage from '../user.vue'

const api = vi.hoisted(() => ({
  getRoleList: vi.fn(),
  getRoleById: vi.fn(),
  getPermissionTree: vi.fn(),
  assignPermissions: vi.fn(),
  getUserList: vi.fn(),
  getUserById: vi.fn(),
  getAllRoles: vi.fn(),
  assignRoles: vi.fn()
}))

vi.mock('@/api/modules/system-role', () => api)
vi.mock('@/api/modules/system-user', () => api)
vi.mock('@/api/modules/system-permission', () => api)
vi.mock('vue-i18n', () => ({ useI18n: () => ({ t: (key: string) => key }) }))
vi.mock('@/components/common', () => ({
  PageHeader: { template: '<header />' },
  LumTablePanel: { props: ['data'], template: '<el-table :data="data"><slot /></el-table>' }
}))

const role = { roleId: 1, roleName: '运营', status: 1 }
const user = { userId: 2, username: 'operator', status: 1 }
let page: VueWrapper

beforeEach(() => {
  vi.resetAllMocks()
  api.getRoleList.mockResolvedValue({ data: { records: [role] } })
  api.getUserList.mockResolvedValue({ data: { records: [user] } })
  api.getAllRoles.mockResolvedValue({ data: [role] })
})

afterEach(() => page?.unmount())

async function openAssignment(component: typeof RolePage | typeof UserPage, label: string) {
  page = mount(component, {
    attachTo: document.body,
    global: {
      plugins: [ElementPlus],
      directives: { permission: () => {} },
      stubs: { ElDropdown: true }
    }
  })
  await flushPromises()
  await button(label).trigger('click')
  await flushPromises()
}

function button(label: string) {
  const match = new DOMWrapper(document.body).findAll('button').find(button => button.text() === label)
  if (!match) throw new Error(`Button not found: ${label}`)
  return match
}

it('restores saved permission nodes without selecting their unassigned descendants', async () => {
  const menu = { permissionId: 10, permissionName: '权限菜单' }
  const read = { permissionId: 11, permissionName: '查看' }
  const edit = { permissionId: 12, permissionName: '编辑' }
  api.getPermissionTree.mockResolvedValue({ data: [{ ...menu, children: [read, edit] }] })
  api.getRoleById.mockResolvedValue({ data: { ...role, permissions: [menu, read] } })

  await openAssignment(RolePage, 'system.role.assignPermissions')

  const checkboxes = new DOMWrapper(document.body).findAll<HTMLInputElement>('.permission-tree input[type="checkbox"]')
  expect(checkboxes.map(checkbox => checkbox.element.checked)).toEqual([true, true, false])
  await button('common.ok').trigger('click')
  expect(api.assignPermissions).toHaveBeenCalledWith(role.roleId, [10, 11])
  await flushPromises()
})

it('shows assigned role names even when they are missing from the options response', async () => {
  const assigned = { roleId: 3, roleName: '审计', status: 0 }
  api.getUserById.mockResolvedValueOnce({ data: { ...user, roles: [assigned] } })
    .mockResolvedValueOnce({ data: { ...user, roles: [role] } })

  await openAssignment(UserPage, 'system.user.assignRoles')

  expect(new DOMWrapper(document.body).get('.el-select .el-tag').text()).toBe(assigned.roleName)
  await button('common.ok').trigger('click')
  expect(api.assignRoles).toHaveBeenCalledWith(user.userId, [assigned.roleId])
  await flushPromises()

  await button('system.user.assignRoles').trigger('click')
  await flushPromises()
  expect(new DOMWrapper(document.body).get('.el-select .el-tag').text()).toBe(role.roleName)
})

it('requires a successful detail load before allowing a replacement', async () => {
  api.getUserById.mockRejectedValueOnce(new Error('Unavailable'))
    .mockResolvedValueOnce({ data: { ...user, roles: [role] } })

  await openAssignment(UserPage, 'system.user.assignRoles')

  expect(button('common.ok').attributes('disabled')).toBeDefined()
  expect(api.assignRoles).not.toHaveBeenCalled()

  await button('common.refresh').trigger('click')
  await flushPromises()
  expect(new DOMWrapper(document.body).get('.el-select .el-tag').text()).toBe(role.roleName)
  expect(button('common.ok').attributes('disabled')).toBeUndefined()
})
