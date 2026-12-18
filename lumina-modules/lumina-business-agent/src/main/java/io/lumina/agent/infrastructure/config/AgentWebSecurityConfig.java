package io.lumina.agent.infrastructure.config;

import io.jsonwebtoken.JwtException;
import io.lumina.agent.api.controller.AgentController;
import io.lumina.common.core.BaseContext;
import io.lumina.common.core.ErrorCode;
import io.lumina.common.core.LoginContext;
import io.lumina.common.core.LoginUser;
import io.lumina.common.exception.BusinessException;
import io.lumina.common.util.JwtUtil;
import io.lumina.framework.cache.RedisCacheManager;
import io.lumina.framework.web.PermissionChecks;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpHeaders;
import org.springframework.web.method.HandlerMethod;
import org.springframework.web.servlet.AsyncHandlerInterceptor;
import org.springframework.web.servlet.config.annotation.InterceptorRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

/** 初始化 Agent 管理接口的登录上下文并执行权限校验。 */
@Configuration
@RequiredArgsConstructor
public class AgentWebSecurityConfig implements WebMvcConfigurer {

    private final JwtUtil jwtUtil;
    private final RedisCacheManager redisCacheManager;

    @Override
    public void addInterceptors(InterceptorRegistry registry) {
        registry.addInterceptor(new LoginContextInterceptor(jwtUtil, redisCacheManager))
                .addPathPatterns("/api/**", "/agents/**")
                // 单体模式先由 Base 的租户隔离拦截器初始化上下文（order=1）。
                .order(2);
    }

    private record LoginContextInterceptor(JwtUtil jwtUtil, RedisCacheManager redisCacheManager)
            implements AsyncHandlerInterceptor {

        @Override
        public boolean preHandle(HttpServletRequest request, HttpServletResponse response, Object handler) {
            if (!isAgentController(handler)) {
                return true;
            }
            if (BaseContext.getUserId() == null) {
                authenticate(request);
            }
            try {
                PermissionChecks.check((HandlerMethod) handler);
                return true;
            } catch (RuntimeException e) {
                BaseContext.clear();
                throw e;
            }
        }

        private void authenticate(HttpServletRequest request) {

            String authorization = request.getHeader(HttpHeaders.AUTHORIZATION);
            if (authorization == null || !authorization.startsWith("Bearer ")) {
                throw new BusinessException(ErrorCode.UNAUTHORIZED);
            }

            String token = authorization.substring("Bearer ".length());
            LoginUser user;
            try {
                user = jwtUtil.parseTokenToLoginUser(token);
            } catch (JwtException | IllegalArgumentException | NullPointerException e) {
                throw new BusinessException(ErrorCode.TOKEN_INVALID);
            }
            if (user.getUserId() == null || redisCacheManager.isTokenBlacklisted(token)) {
                throw new BusinessException(ErrorCode.TOKEN_INVALID);
            }

            String snapshot = redisCacheManager.getPermissionSnapshot(user.getUserId());
            String[] permissions = snapshot == null ? user.getPermissions() : snapshot.split(",");
            Long tenantId = user.getTenantId() != null ? user.getTenantId() : 0L;
            BaseContext.setCurrent(new LoginContext(
                    tenantId, user.getUserId(), user.getUsername(), user.getRoles(), permissions));
        }

        @Override
        public void afterCompletion(HttpServletRequest request, HttpServletResponse response,
                                    Object handler, Exception exception) {
            clearAgentContext(handler);
        }

        @Override
        public void afterConcurrentHandlingStarted(HttpServletRequest request, HttpServletResponse response,
                                                   Object handler) {
            clearAgentContext(handler);
        }

        private void clearAgentContext(Object handler) {
            if (isAgentController(handler)) {
                BaseContext.clear();
            }
        }

        private boolean isAgentController(Object handler) {
            return handler instanceof HandlerMethod method
                    && method.getBeanType().getPackageName().equals(AgentController.class.getPackageName());
        }
    }
}
