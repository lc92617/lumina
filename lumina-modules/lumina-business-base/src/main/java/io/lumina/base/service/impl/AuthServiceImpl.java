package io.lumina.base.service.impl;

import io.lumina.base.api.dto.LoginDTO;
import io.lumina.base.api.vo.LoginVO;
import io.lumina.base.domain.model.Role;
import io.lumina.base.domain.model.User;
import io.lumina.base.infrastructure.entity.PermissionDO;
import io.lumina.base.infrastructure.entity.RoleDO;
import io.lumina.base.infrastructure.entity.TenantDO;
import io.lumina.base.infrastructure.entity.UserDO;
import io.lumina.base.infrastructure.mapper.TenantMapper;
import io.lumina.base.infrastructure.mapper.UserMapper;
import io.lumina.base.infrastructure.mapper.RoleMapper;
import io.lumina.base.infrastructure.mapper.PermissionMapper;
import io.lumina.base.service.AuthService;
import io.lumina.base.service.OnlineUserService;
import io.lumina.common.core.BaseContext;
import io.lumina.common.core.ErrorCode;
import io.lumina.common.core.LoginContext;
import io.lumina.common.core.LoginUser;
import io.lumina.common.core.R;
import io.lumina.common.exception.BusinessException;
import io.lumina.common.util.JwtUtil;
import io.lumina.common.util.PasswordUtil;
import io.lumina.framework.cache.RedisCacheManager;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.BeanUtils;
import org.springframework.stereotype.Service;

import java.time.LocalDateTime;
import java.util.*;
import java.util.stream.Collectors;

/**
 * 认证服务实现
 *
 * @author Lumina Team
 * @since 1.0.0
 */
@Slf4j
@Service
@RequiredArgsConstructor
public class AuthServiceImpl implements AuthService {

    private static final String LUMINA_MODULE = "lumina";
    private static final String WEALTH_ADVISOR_MODULE = "ai-wealth-advisor-agent";

    private final UserMapper userMapper;

    private final TenantMapper tenantMapper;

    private final RoleMapper roleMapper;

    private final PermissionMapper permissionMapper;

    private final JwtUtil jwtUtil;

    private final RedisCacheManager redisCacheManager;

    private final OnlineUserService onlineUserService;

    @Override
    public LoginVO login(LoginDTO loginDTO) {
        log.info("用户登录请求: tenantId={}, username={}", loginDTO.getTenantId(), loginDTO.getUsername());

        // 1. 确定租户 ID（默认为 0，即系统租户）
        Long tenantId = loginDTO.getTenantId() != null ? loginDTO.getTenantId() : 0L;

        // 2. 查询用户（支持租户隔离）
        UserDO userDO = userMapper.selectByTenantIdAndUsername(tenantId, loginDTO.getUsername());

        if (userDO == null) {
            throw new BusinessException(ErrorCode.LOGIN_FAILED);
        }

        // 3. 验证密码（使用 BCrypt 加密验证）
        if (!PasswordUtil.verify(loginDTO.getPassword(), userDO.getPassword())) {
            throw new BusinessException(ErrorCode.LOGIN_FAILED);
        }

        // 4. 检查用户状态
        if (userDO.getStatus() == 0) {
            throw new BusinessException(ErrorCode.USER_DISABLED);
        }

        // 5-11. 装载角色权限并签发 JWT（与 OAuth2 登录共用）
        return issueLogin(userDO);
    }

    @Override
    public LoginVO loginByUserId(Long userId) {
        UserDO userDO = userMapper.selectByUserId(userId);
        if (userDO == null) {
            throw new BusinessException(ErrorCode.LOGIN_FAILED, "用户不存在");
        }
        if (userDO.getStatus() == 0) {
            throw new BusinessException(ErrorCode.USER_DISABLED);
        }
        return issueLogin(userDO);
    }

    /**
     * 装载角色/权限并签发 JWT（账号密码登录与 OAuth2 三方登录共用）
     */
    private LoginVO issueLogin(UserDO userDO) {
        LoginContext previous = BaseContext.current();
        BaseContext.setCurrent(new LoginContext(userDO.getTenantId(), userDO.getUserId(), userDO.getUsername(), null, null));
        try {
            return issueTenantLogin(userDO);
        } finally {
            BaseContext.setCurrent(previous);
        }
    }

    private LoginVO issueTenantLogin(UserDO userDO) {
        // 1. 转换为领域模型
        User user = toDomain(userDO);

        // 2. 加载用户角色（过滤禁用的角色）
        List<RoleDO> roleDOs = roleMapper.selectRolesByUserId(user.getUserId());
        List<Role> roles = roleDOs.stream()
                .filter(roleDO -> roleDO.getStatus() != 0)  // 过滤禁用的角色
                .map(this::toRoleDomain)
                .collect(Collectors.toList());

        if (roles.isEmpty()) {
            throw new BusinessException(ErrorCode.LOGIN_FAILED, "用户没有有效的角色");
        }

        user.setRoles(roles);

        // 3. 加载角色权限
        if (!roles.isEmpty()) {
            List<Long> roleIds = roles.stream()
                    .map(Role::getRoleId)
                    .collect(Collectors.toList());

            List<Long> permissionIds = roleMapper.selectPermissionIdsByRoleIds(roleIds);

            if (!permissionIds.isEmpty()) {
                var permissions = permissionMapper.selectPermissionsByIds(permissionIds);
                user.setPermissions(permissions.stream()
                        .map(this::toPermissionDomain)
                        .collect(Collectors.toList()));
            }
        }

        // 4. 生成 JWT Token
        Map<String, Object> claims = new HashMap<>();
        claims.put("userId", user.getUserId());
        claims.put("username", user.getUsername());
        claims.put("tenantId", user.getTenantId());
        claims.put("roles", String.join(",", user.getRoleCodes()));
        claims.put("permissions", String.join(",", user.getPermissionCodes()));

        String token = jwtUtil.generateToken(user.getUsername(), claims);

        // 5. 缓存权限快照（供 Gateway 实时读取）
        redisCacheManager.cachePermissionSnapshot(user.getUserId(),
                String.join(",", user.getPermissionCodes()));

        // 6. 记录在线用户
        onlineUserService.recordLogin(user.getUserId(), user.getUsername());

        // 7. 构建响应
        LoginVO loginVO = new LoginVO();
        loginVO.setToken(token);
        loginVO.setTokenType("Bearer");
        loginVO.setUserId(user.getUserId());
        loginVO.setUsername(user.getUsername());
        loginVO.setTenantId(user.getTenantId());
        loginVO.setNickname(user.getNickname());
        loginVO.setRoles(user.getRoleCodes().toArray(new String[0]));
        loginVO.setPermissions(user.getPermissionCodes().toArray(new String[0]));
        loginVO.setExpiration(jwtUtil.getExpiration(token).getTime());

        log.info("用户登录成功: userId={}, username={}, tenantId={}, roles={}",
                user.getUserId(), user.getUsername(), user.getTenantId(), user.getRoleCodes());

        return loginVO;
    }

    /** 使用现行角色授权计算工作台访问权限。 */
    @Override
    public WealthAppGrant getWealthAppGrant(String token) {
        ModuleGrants grants = loadModuleGrants(token);
        List<String> permissions = grants.permissions().stream()
                .map(PermissionDO::getPermissionCode)
                .filter(code -> code != null && code.startsWith("wealth:app:") && !"wealth:app:access".equals(code))
                .distinct()
                .toList();
        UserDO user = grants.user();
        return new WealthAppGrant(user.getTenantId(), user.getUserId(), user.getUsername(),
                permissions, grants.administrator());
    }

    @Override
    public List<String> listAccessibleModules(String token) {
        ModuleGrants grants = loadModuleGrants(token);
        if (grants.administrator()) {
            return List.of(LUMINA_MODULE, WEALTH_ADVISOR_MODULE);
        }
        return grants.permissions().stream()
                .map(PermissionDO::getModuleCode)
                .filter(code -> LUMINA_MODULE.equals(code) || WEALTH_ADVISOR_MODULE.equals(code))
                .distinct()
                .toList();
    }

    private ModuleGrants loadModuleGrants(String token) {
        if (!jwtUtil.validateToken(token) || redisCacheManager.isTokenBlacklisted(token)) {
            throw new BusinessException(ErrorCode.UNAUTHORIZED);
        }
        LoginUser login = jwtUtil.parseTokenToLoginUser(token);
        if (login.getUserId() == null || login.getTenantId() == null) {
            throw new BusinessException(ErrorCode.UNAUTHORIZED);
        }
        UserDO user = userMapper.selectByUserId(login.getUserId());
        if (user == null || !Objects.equals(user.getTenantId(), login.getTenantId())
                || !Integer.valueOf(1).equals(user.getStatus())) {
            throw new BusinessException(ErrorCode.UNAUTHORIZED);
        }
        if (user.getTenantId() != 0L) {
            TenantDO tenant = tenantMapper.selectById(user.getTenantId());
            if (tenant == null || !Integer.valueOf(1).equals(tenant.getStatus())
                    || (tenant.getExpireTime() != null && !tenant.getExpireTime().isAfter(LocalDateTime.now()))) {
                throw new BusinessException(ErrorCode.UNAUTHORIZED);
            }
        }
        LoginContext previous = BaseContext.current();
        BaseContext.setCurrent(new LoginContext(user.getTenantId(), user.getUserId(), user.getUsername(), null, null));
        try {
            List<RoleDO> roles = roleMapper.selectRolesByUserId(user.getUserId()).stream()
                    .filter(role -> Objects.equals(role.getTenantId(), user.getTenantId()) && Integer.valueOf(1).equals(role.getStatus()))
                    .toList();
            boolean administrator = user.getTenantId() == 0L && roles.stream()
                    .anyMatch(role -> "SUPER_ADMIN".equals(role.getRoleCode()));
            List<Long> roleIds = roles.stream().map(RoleDO::getRoleId).toList();
            List<Long> permissionIds = roleIds.isEmpty() ? List.of() : roleMapper.selectPermissionIdsByRoleIds(roleIds);
            List<PermissionDO> permissions = permissionIds.isEmpty() ? List.of() : permissionMapper.selectPermissionsByIds(permissionIds)
                    .stream()
                    .filter(permission -> Integer.valueOf(1).equals(permission.getStatus()))
                    .toList();
            return new ModuleGrants(user, permissions, administrator);
        } finally {
            BaseContext.setCurrent(previous);
        }
    }

    private record ModuleGrants(UserDO user, List<PermissionDO> permissions, boolean administrator) {
    }

    @Override
    public void logout(String token) {
        log.info("用户登出");

        if (token == null || token.isEmpty()) {
            return;
        }

        // 1. 黑名单写入（失败要报错）
        try {
            long remainingTtl = (jwtUtil.getExpiration(token).getTime() - System.currentTimeMillis()) / 1000;
            if (remainingTtl > 0) {
                redisCacheManager.addTokenToBlacklist(token, remainingTtl);
            }
        } catch (Exception e) {
            log.error("登出时 Redis 黑名单写入失败: {}", e.getMessage());
            throw new BusinessException(ErrorCode.INTERNAL_ERROR, "登出失败，请重试");
        }

        // 2. 清除在线记录（失败不影响登出）
        try {
            io.lumina.common.core.LoginUser loginUser = jwtUtil.parseTokenToLoginUser(token);
            if (loginUser != null && loginUser.getUserId() != null) {
                onlineUserService.recordLogout(loginUser.getUserId());
                log.info("清除在线记录: userId={}", loginUser.getUserId());
            }
        } catch (Exception e) {
            log.warn("清除在线记录失败（不影响登出）: {}", e.getMessage());
        }
    }

    /**
     * DO -> Domain 转换（用户）
     */
    private User toDomain(UserDO userDO) {
        User user = new User();
        BeanUtils.copyProperties(userDO, user);
        return user;
    }

    /**
     * DO -> Domain 转换（角色）
     */
    private Role toRoleDomain(RoleDO roleDO) {
        Role role = new Role();
        BeanUtils.copyProperties(roleDO, role);
        return role;
    }

    /**
     * DO -> Domain 转换（权限）
     */
    private io.lumina.base.domain.model.Permission toPermissionDomain(io.lumina.base.infrastructure.entity.PermissionDO permissionDO) {
        io.lumina.base.domain.model.Permission permission = new io.lumina.base.domain.model.Permission();
        BeanUtils.copyProperties(permissionDO, permission);
        return permission;
    }
}
