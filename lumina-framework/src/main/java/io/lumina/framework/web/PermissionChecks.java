package io.lumina.framework.web;

import io.lumina.common.annotation.RequirePermission;
import io.lumina.common.core.BaseContext;
import io.lumina.common.core.ErrorCode;
import io.lumina.common.exception.BusinessException;
import org.springframework.web.method.HandlerMethod;

import java.util.Arrays;
import java.util.function.Predicate;

/** 执行管理接口声明的权限要求。 */
public final class PermissionChecks {

    private PermissionChecks() {
    }

    public static void check(HandlerMethod handler) {
        RequirePermission permission = handler.getMethodAnnotation(RequirePermission.class);
        if (permission == null) {
            permission = handler.getBeanType().getAnnotation(RequirePermission.class);
        }
        if (permission != null) {
            check(permission.value(), permission.requireAll());
        }
    }

    public static void check(String[] required, boolean requireAll) {
        if (required.length == 0 || BaseContext.isSuperAdmin()) {
            return;
        }
        String[] granted = BaseContext.getPermissions();
        if (granted == null || granted.length == 0) {
            throw new BusinessException(ErrorCode.PERMISSION_DENIED, "没有权限，无权访问");
        }
        Predicate<String> hasPermission = Arrays.asList(granted)::contains;
        boolean allowed = requireAll ? Arrays.stream(required).allMatch(hasPermission)
                : Arrays.stream(required).anyMatch(hasPermission);
        if (!allowed) {
            throw new BusinessException(ErrorCode.PERMISSION_DENIED, "权限不足，需要权限: " + String.join(", ", required));
        }
    }
}
