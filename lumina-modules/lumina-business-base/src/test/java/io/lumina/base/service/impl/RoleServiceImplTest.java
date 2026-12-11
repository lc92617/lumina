package io.lumina.base.service.impl;

import io.lumina.base.api.dto.role.AssignPermissionDTO;
import io.lumina.base.api.dto.role.CreateRoleDTO;
import io.lumina.base.api.dto.role.UpdateRoleDTO;
import io.lumina.base.infrastructure.entity.PermissionDO;
import io.lumina.base.infrastructure.entity.RoleDO;
import io.lumina.base.infrastructure.mapper.PermissionMapper;
import io.lumina.base.infrastructure.mapper.RoleMapper;
import io.lumina.base.infrastructure.mapper.RolePermissionMapper;
import io.lumina.base.infrastructure.mapper.UserRoleMapper;
import io.lumina.common.core.BaseContext;
import io.lumina.common.core.ErrorCode;
import io.lumina.common.exception.BusinessException;
import io.lumina.framework.cache.RedisCacheManager;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.argThat;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

/**
 * RoleServiceImpl 单元测试
 *
 * <p>覆盖租户隔离、系统角色保护、角色使用校验。
 *
 * @author Lumina Team
 * @since 1.1.0
 */
@ExtendWith(MockitoExtension.class)
class RoleServiceImplTest {

    @InjectMocks
    private RoleServiceImpl roleService;

    @Mock
    private RoleMapper roleMapper;

    @Mock
    private RolePermissionMapper rolePermissionMapper;

    @Mock
    private UserRoleMapper userRoleMapper;

    @Mock
    private PermissionMapper permissionMapper;

    @Mock
    private RedisCacheManager redisCacheManager;

    @AfterEach
    void tearDown() {
        BaseContext.clear();
    }

    @Test
    void createRoleSuccess() {
        BaseContext.setTenantId(1L);
        CreateRoleDTO dto = new CreateRoleDTO();
        dto.setRoleCode("EDITOR");
        dto.setRoleName("编辑");

        when(roleMapper.selectOne(any())).thenReturn(null);
        when(roleMapper.insert(any(RoleDO.class))).thenAnswer(inv -> {
            ((RoleDO) inv.getArgument(0)).setRoleId(50L);
            return 1;
        });

        Long roleId = roleService.createRole(dto);
        assertThat(roleId).isEqualTo(50L);
    }

    @Test
    void createRoleDuplicateThrows() {
        BaseContext.setTenantId(1L);
        CreateRoleDTO dto = new CreateRoleDTO();
        dto.setRoleCode("DUP");

        when(roleMapper.selectOne(any())).thenReturn(new RoleDO());

        assertThatThrownBy(() -> roleService.createRole(dto))
                .isInstanceOf(BusinessException.class);
    }

    @Test
    void updateRoleCrossTenantThrows() {
        BaseContext.setTenantId(1L);
        UpdateRoleDTO dto = new UpdateRoleDTO();
        dto.setRoleId(10L);

        RoleDO role = new RoleDO();
        role.setTenantId(2L);
        when(roleMapper.selectById(10L)).thenReturn(role);

        assertThatThrownBy(() -> roleService.updateRole(dto))
                .isInstanceOf(BusinessException.class);
    }

    @Test
    void updateSystemRoleThrows() {
        BaseContext.setTenantId(0L);
        UpdateRoleDTO dto = new UpdateRoleDTO();
        dto.setRoleId(1L);

        RoleDO role = new RoleDO();
        role.setTenantId(0L);
        when(roleMapper.selectById(1L)).thenReturn(role);

        assertThatThrownBy(() -> roleService.updateRole(dto))
                .isInstanceOf(BusinessException.class);
    }

    @Test
    void deleteRoleInUseThrows() {
        BaseContext.setTenantId(1L);

        RoleDO role = new RoleDO();
        role.setTenantId(1L);
        when(roleMapper.selectById(10L)).thenReturn(role);
        when(userRoleMapper.selectCount(any())).thenReturn(3L);

        assertThatThrownBy(() -> roleService.deleteRole(10L))
                .isInstanceOf(BusinessException.class);
    }

    @Test
    void deleteSystemRoleThrows() {
        BaseContext.setTenantId(0L);

        RoleDO role = new RoleDO();
        role.setTenantId(0L);
        when(roleMapper.selectById(1L)).thenReturn(role);

        assertThatThrownBy(() -> roleService.deleteRole(1L))
                .isInstanceOf(BusinessException.class);
    }

    @Test
    void assignPermissionsToCustomSystemRoleSucceeds() {
        BaseContext.setTenantId(0L);
        AssignPermissionDTO dto = new AssignPermissionDTO();
        dto.setRoleId(10L);
        dto.setPermissionIds(List.of(25L));

        RoleDO role = new RoleDO();
        role.setTenantId(0L);
        role.setRoleCode("WEALTH_RESEARCH");
        when(roleMapper.selectById(10L)).thenReturn(role);
        when(permissionMapper.selectBatchIds(List.of(25L))).thenReturn(List.of(new PermissionDO()));

        assertThat(roleService.assignPermissions(dto)).isTrue();
        verify(rolePermissionMapper).delete(any());
        verify(rolePermissionMapper).insertBatch(argThat(
                permissions -> permissions.size() == 1
                        && Long.valueOf(10L).equals(permissions.get(0).getRoleId())
                        && Long.valueOf(25L).equals(permissions.get(0).getPermissionId())));
        verify(redisCacheManager).evictAllPermissionSnapshots();
    }

    @ParameterizedTest
    @ValueSource(strings = {"SUPER_ADMIN", "SYSTEM_ADMIN"})
    void assignPermissionsToBuiltInSystemAdministratorThrows(String roleCode) {
        BaseContext.setTenantId(0L);
        AssignPermissionDTO dto = new AssignPermissionDTO();
        dto.setRoleId(10L);
        dto.setPermissionIds(List.of(25L));

        RoleDO role = new RoleDO();
        role.setTenantId(0L);
        role.setRoleCode(roleCode);
        when(roleMapper.selectById(10L)).thenReturn(role);

        assertThatThrownBy(() -> roleService.assignPermissions(dto))
                .isInstanceOfSatisfying(BusinessException.class,
                        exception -> assertThat(exception.getErrorCode()).isEqualTo(ErrorCode.SYSTEM_ROLE_PROTECTED));
        verifyNoInteractions(rolePermissionMapper, redisCacheManager);
    }

    @Test
    void assignPermissionsAcrossTenantsThrows() {
        BaseContext.setTenantId(1L);
        AssignPermissionDTO dto = new AssignPermissionDTO();
        dto.setRoleId(10L);
        dto.setPermissionIds(List.of(25L));

        RoleDO role = new RoleDO();
        role.setTenantId(0L);
        role.setRoleCode("WEALTH_RESEARCH");
        when(roleMapper.selectById(10L)).thenReturn(role);

        assertThatThrownBy(() -> roleService.assignPermissions(dto))
                .isInstanceOfSatisfying(BusinessException.class,
                        exception -> assertThat(exception.getErrorCode()).isEqualTo(ErrorCode.FORBIDDEN));
        verifyNoInteractions(rolePermissionMapper, redisCacheManager);
    }

    @Test
    void getRoleByIdNotFoundThrows() {
        when(roleMapper.selectById(99L)).thenReturn(null);

        assertThatThrownBy(() -> roleService.getRoleById(99L))
                .isInstanceOf(BusinessException.class);
    }
}
