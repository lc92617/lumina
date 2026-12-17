package io.lumina.gateway.filter;

import io.lumina.common.core.LoginUser;
import io.lumina.common.util.JwtUtil;
import io.lumina.gateway.config.WhitelistConfig;
import lombok.extern.slf4j.Slf4j;
import org.springframework.cloud.gateway.filter.GatewayFilter;
import org.springframework.cloud.gateway.filter.factory.AbstractGatewayFilterFactory;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.server.reactive.ServerHttpRequest;
import org.springframework.stereotype.Component;
import org.springframework.web.server.ServerWebExchange;
import reactor.core.publisher.Mono;
import reactor.core.scheduler.Schedulers;

/**
 * JWT 认证过滤器
 *
 * 在 Gateway 中验证 JWT Token
 *
 * 类名必须以 GatewayFilterFactory 结尾，Spring Cloud Gateway 才能通过
 * application.yml 中 `name: JwtAuthentication` 找到本类。
 *
 * @author Lumina Team
 * @since 1.0.0
 */
@Slf4j
@Component
public class JwtAuthenticationGatewayFilterFactory extends AbstractGatewayFilterFactory<JwtAuthenticationGatewayFilterFactory.Config> {

    private static final String TOKEN_BLACKLIST_KEY_PREFIX = "token:blacklist:";
    private static final String PERM_SNAPSHOT_KEY_PREFIX = "user:perms:";

    private static final String[] TRUSTED_IDENTITY_HEADERS = {
            "X-User-Id", "X-Username", "X-Tenant-Id", "X-Roles", "X-Permissions"
    };

    private final JwtUtil jwtUtil;

    private final WhitelistConfig whitelistConfig;

    private final StringRedisTemplate stringRedisTemplate;

    public JwtAuthenticationGatewayFilterFactory(JwtUtil jwtUtil,
                                                 WhitelistConfig whitelistConfig,
                                                 StringRedisTemplate stringRedisTemplate) {
        super(Config.class);
        this.jwtUtil = jwtUtil;
        this.whitelistConfig = whitelistConfig;
        this.stringRedisTemplate = stringRedisTemplate;
    }

    @Override
    public GatewayFilter apply(Config config) {
        return (exchange, chain) -> {
            // 无论是否白名单，先剥离客户端可能携带的身份头，防止伪造身份透传到下游
            ServerHttpRequest strippedRequest = exchange.getRequest().mutate()
                    .headers(h -> {
                        for (String name : TRUSTED_IDENTITY_HEADERS) {
                            h.remove(name);
                        }
                    })
                    .build();
            ServerWebExchange strippedExchange = exchange.mutate().request(strippedRequest).build();

            String path = strippedRequest.getURI().getPath();

            // 检查白名单（支持配置文件配置）
            if (whitelistConfig.isWhitelisted(path)) {
                log.debug("路径在白名单中，跳过认证: path={}", path);
                return chain.filter(strippedExchange);
            }

            // 获取 Authorization header
            String authHeader = strippedRequest.getHeaders().getFirst(HttpHeaders.AUTHORIZATION);

            if (authHeader == null || !authHeader.startsWith("Bearer ")) {
                log.warn("缺少或无效的 Authorization header: path={}", path);
                return unauthorized(strippedExchange);
            }

            // 提取 token
            String token = authHeader.substring(7);

            return authenticate(strippedExchange, token, path)
                    .switchIfEmpty(Mono.defer(() -> unauthorized(strippedExchange).then(Mono.empty())))
                    .flatMap(chain::filter);
        };
    }

    public static class Config {
        // 配置属性（如果需要）
    }

    private Mono<ServerWebExchange> authenticate(ServerWebExchange exchange, String token, String path) {
        return Mono.defer(() -> {
            if (!jwtUtil.validateToken(token)) {
                log.warn("Token 验证失败: path={}", path);
                return Mono.<ServerWebExchange>empty();
            }

            return isTokenBlacklisted(token).flatMap(blacklisted -> {
                if (blacklisted) {
                    log.warn("Token 已在黑名单中: path={}", path);
                    return Mono.empty();
                }

                LoginUser loginUser = jwtUtil.parseTokenToLoginUser(token);
                return resolvePermissions(loginUser).map(permissions -> {
                    ServerHttpRequest request = exchange.getRequest().mutate()
                            .header("X-User-Id", String.valueOf(loginUser.getUserId()))
                            .header("X-Username", loginUser.getUsername())
                            .header("X-Tenant-Id", loginUser.getTenantId() != null ? String.valueOf(loginUser.getTenantId()) : "0")
                            .header("X-Roles", loginUser.getRoles() != null ? String.join(",", loginUser.getRoles()) : "")
                            .header("X-Permissions", permissions)
                            .build();
                    log.debug("JWT 认证成功: username={}, path={}", loginUser.getUsername(), path);
                    return exchange.mutate().request(request).build();
                });
            });
        }).onErrorResume(e -> {
            log.error("Token 处理失败: path={}", path, e);
            return Mono.empty();
        });
    }

    private Mono<Void> unauthorized(ServerWebExchange exchange) {
        exchange.getResponse().setStatusCode(HttpStatus.UNAUTHORIZED);
        return exchange.getResponse().setComplete();
    }

    private Mono<Boolean> isTokenBlacklisted(String token) {
        return Mono.fromCallable(() -> stringRedisTemplate.hasKey(TOKEN_BLACKLIST_KEY_PREFIX + token))
                .subscribeOn(Schedulers.boundedElastic())
                .defaultIfEmpty(false)
                .onErrorResume(e -> {
                    log.warn("Token 黑名单检查失败，降级放行: {}", e.getMessage());
                    return Mono.just(false);
                });
    }

    /**
     * 解析用户权限：优先读 Redis 快照（实时），未命中回退 JWT claims（不写 Redis）
     */
    private Mono<String> resolvePermissions(LoginUser loginUser) {
        String jwtPerms = loginUser.getPermissions() != null
                ? String.join(",", loginUser.getPermissions()) : "";

        if (loginUser.getUserId() == null) {
            return Mono.just(jwtPerms);
        }

        String key = PERM_SNAPSHOT_KEY_PREFIX + loginUser.getUserId();
        return Mono.fromCallable(() -> stringRedisTemplate.opsForValue().get(key))
                .subscribeOn(Schedulers.boundedElastic())
                .defaultIfEmpty(jwtPerms)
                .onErrorResume(e -> {
                    log.warn("权限快照读取失败，降级 JWT claims: userId={}, error={}",
                            loginUser.getUserId(), e.getMessage());
                    return Mono.just(jwtPerms);
                });
    }
}
