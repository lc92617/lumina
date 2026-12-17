package io.lumina.gateway.filter;

import io.lumina.common.core.LoginUser;
import io.lumina.common.util.JwtUtil;
import io.lumina.gateway.config.WhitelistConfig;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.mockito.ArgumentCaptor;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.cloud.gateway.filter.GatewayFilter;
import org.springframework.cloud.gateway.filter.GatewayFilterChain;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.ValueOperations;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.mock.http.server.reactive.MockServerHttpRequest;
import org.springframework.mock.web.server.MockServerWebExchange;
import org.springframework.web.server.ServerWebExchange;
import reactor.core.publisher.Mono;
import reactor.core.scheduler.Schedulers;
import reactor.test.StepVerifier;

import java.time.Duration;
import java.util.Arrays;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

/**
 * JwtAuthenticationGatewayFilterFactory 单元测试
 *
 * @author Lumina Team
 * @since 2.0.0
 */
@ExtendWith(MockitoExtension.class)
class JwtAuthenticationGatewayFilterFactoryTest {

    private JwtAuthenticationGatewayFilterFactory filterFactory;

    @Mock
    private JwtUtil jwtUtil;

    @Mock
    private StringRedisTemplate stringRedisTemplate;

    @Mock
    private ValueOperations<String, String> redisValues;

    private WhitelistConfig whitelistConfig;

    @BeforeEach
    void setUp() {
        whitelistConfig = new WhitelistConfig();
        whitelistConfig.setPaths(Arrays.asList("/api/v1/auth/login", "/actuator/**"));
        filterFactory = new JwtAuthenticationGatewayFilterFactory(jwtUtil, whitelistConfig, stringRedisTemplate);
    }

    @Test
    void whitelistPathBypassAuth() {
        GatewayFilter filter = filterFactory.apply(new JwtAuthenticationGatewayFilterFactory.Config());
        MockServerHttpRequest request = MockServerHttpRequest
                .post("/api/v1/auth/login")
                .build();
        MockServerWebExchange exchange = MockServerWebExchange.from(request);
        GatewayFilterChain chain = mock(GatewayFilterChain.class);
        when(chain.filter(any())).thenReturn(Mono.empty());

        StepVerifier.create(filter.filter(exchange, chain))
                .verifyComplete();

        assertThat(exchange.getResponse().getStatusCode()).isNull();
    }

    @Test
    void actuatorWildcardBypassAuth() {
        GatewayFilter filter = filterFactory.apply(new JwtAuthenticationGatewayFilterFactory.Config());
        MockServerHttpRequest request = MockServerHttpRequest
                .get("/actuator/health")
                .build();
        MockServerWebExchange exchange = MockServerWebExchange.from(request);
        GatewayFilterChain chain = mock(GatewayFilterChain.class);
        when(chain.filter(any())).thenReturn(Mono.empty());

        StepVerifier.create(filter.filter(exchange, chain))
                .verifyComplete();
    }

    @Test
    void missingAuthHeaderReturnsUnauthorized() {
        GatewayFilter filter = filterFactory.apply(new JwtAuthenticationGatewayFilterFactory.Config());
        MockServerHttpRequest request = MockServerHttpRequest
                .get("/api/v1/users")
                .build();
        MockServerWebExchange exchange = MockServerWebExchange.from(request);
        GatewayFilterChain chain = mock(GatewayFilterChain.class);

        StepVerifier.create(filter.filter(exchange, chain))
                .verifyComplete();

        assertThat(exchange.getResponse().getStatusCode()).isEqualTo(HttpStatus.UNAUTHORIZED);
    }

    @Test
    void invalidAuthSchemeReturnsUnauthorized() {
        GatewayFilter filter = filterFactory.apply(new JwtAuthenticationGatewayFilterFactory.Config());
        MockServerHttpRequest request = MockServerHttpRequest
                .get("/api/v1/users")
                .header(HttpHeaders.AUTHORIZATION, "Basic abc123")
                .build();
        MockServerWebExchange exchange = MockServerWebExchange.from(request);
        GatewayFilterChain chain = mock(GatewayFilterChain.class);

        StepVerifier.create(filter.filter(exchange, chain))
                .verifyComplete();

        assertThat(exchange.getResponse().getStatusCode()).isEqualTo(HttpStatus.UNAUTHORIZED);
    }

    @Test
    void invalidTokenReturnsUnauthorized() {
        GatewayFilter filter = filterFactory.apply(new JwtAuthenticationGatewayFilterFactory.Config());
        MockServerHttpRequest request = MockServerHttpRequest
                .get("/api/v1/users")
                .header(HttpHeaders.AUTHORIZATION, "Bearer invalid-token")
                .build();
        MockServerWebExchange exchange = MockServerWebExchange.from(request);
        GatewayFilterChain chain = mock(GatewayFilterChain.class);
        when(jwtUtil.validateToken("invalid-token")).thenReturn(false);

        StepVerifier.create(filter.filter(exchange, chain))
                .verifyComplete();

        assertThat(exchange.getResponse().getStatusCode()).isEqualTo(HttpStatus.UNAUTHORIZED);
    }

    @Test
    void validTokenInjectsUserHeadersAndPassesThrough() {
        GatewayFilter filter = filterFactory.apply(new JwtAuthenticationGatewayFilterFactory.Config());

        LoginUser loginUser = new LoginUser();
        loginUser.setUserId(100L);
        loginUser.setUsername("testuser");
        loginUser.setTenantId(1L);
        loginUser.setRoles(new String[]{"admin"});
        loginUser.setPermissions(new String[]{"user:read", "user:write"});

        MockServerHttpRequest request = MockServerHttpRequest
                .get("/api/v1/users")
                .header(HttpHeaders.AUTHORIZATION, "Bearer valid-token")
                .build();
        MockServerWebExchange exchange = MockServerWebExchange.from(request);
        GatewayFilterChain chain = mock(GatewayFilterChain.class);
        when(chain.filter(any())).thenReturn(Mono.empty());

        when(jwtUtil.validateToken("valid-token")).thenReturn(true);
        when(jwtUtil.parseTokenToLoginUser("valid-token")).thenReturn(loginUser);
        when(stringRedisTemplate.opsForValue()).thenReturn(redisValues);

        StepVerifier.create(filter.filter(exchange, chain))
                .verifyComplete();

        assertThat(exchange.getResponse().getStatusCode()).isNull();
        HttpHeaders headers = forwardedHeaders(chain);
        assertThat(headers.getFirst("X-User-Id")).isEqualTo("100");
        assertThat(headers.getFirst("X-Username")).isEqualTo("testuser");
        assertThat(headers.getFirst("X-Tenant-Id")).isEqualTo("1");
        assertThat(headers.getFirst("X-Roles")).isEqualTo("admin");
        assertThat(headers.getFirst("X-Permissions")).isEqualTo("user:read,user:write");
    }

    @Test
    void blacklistedTokenOnNonBlockingThreadReturnsUnauthorized() {
        GatewayFilter filter = filterFactory.apply(new JwtAuthenticationGatewayFilterFactory.Config());
        MockServerWebExchange exchange = MockServerWebExchange.from(MockServerHttpRequest
                .get("/api/v1/users")
                .header(HttpHeaders.AUTHORIZATION, "Bearer revoked-token"));
        GatewayFilterChain chain = mock(GatewayFilterChain.class);
        when(jwtUtil.validateToken("revoked-token")).thenReturn(true);
        when(stringRedisTemplate.hasKey("token:blacklist:revoked-token")).thenReturn(true);

        StepVerifier.create(Mono.defer(() -> filter.filter(exchange, chain)).subscribeOn(Schedulers.parallel()))
                .expectComplete()
                .verify(Duration.ofSeconds(5));

        assertThat(exchange.getResponse().getStatusCode()).isEqualTo(HttpStatus.UNAUTHORIZED);
        verifyNoInteractions(chain, redisValues);
    }

    @ParameterizedTest
    @ValueSource(strings = {"user:read", ""})
    void cachedPermissionsOnNonBlockingThreadOverrideJwtClaims(String snapshot) {
        GatewayFilter filter = filterFactory.apply(new JwtAuthenticationGatewayFilterFactory.Config());
        MockServerWebExchange exchange = MockServerWebExchange.from(MockServerHttpRequest
                .get("/api/v1/users")
                .header(HttpHeaders.AUTHORIZATION, "Bearer valid-token"));
        GatewayFilterChain chain = mock(GatewayFilterChain.class);
        when(chain.filter(any())).thenReturn(Mono.empty());
        LoginUser loginUser = new LoginUser();
        loginUser.setUserId(100L);
        loginUser.setUsername("testuser");
        loginUser.setPermissions(new String[]{"user:write"});
        when(jwtUtil.validateToken("valid-token")).thenReturn(true);
        when(jwtUtil.parseTokenToLoginUser("valid-token")).thenReturn(loginUser);
        when(stringRedisTemplate.opsForValue()).thenReturn(redisValues);
        when(redisValues.get("user:perms:100")).thenReturn(snapshot);

        StepVerifier.create(Mono.defer(() -> filter.filter(exchange, chain)).subscribeOn(Schedulers.parallel()))
                .expectComplete()
                .verify(Duration.ofSeconds(5));

        assertThat(forwardedHeaders(chain).getFirst("X-Permissions")).isEqualTo(snapshot);
    }

    @Test
    void tokenParseThrowsReturnsUnauthorized() {
        GatewayFilter filter = filterFactory.apply(new JwtAuthenticationGatewayFilterFactory.Config());
        MockServerHttpRequest request = MockServerHttpRequest
                .get("/api/v1/users")
                .header(HttpHeaders.AUTHORIZATION, "Bearer corrupt-token")
                .build();
        MockServerWebExchange exchange = MockServerWebExchange.from(request);
        GatewayFilterChain chain = mock(GatewayFilterChain.class);
        when(jwtUtil.validateToken("corrupt-token")).thenReturn(true);
        when(jwtUtil.parseTokenToLoginUser("corrupt-token")).thenThrow(new RuntimeException("parse error"));

        StepVerifier.create(filter.filter(exchange, chain))
                .verifyComplete();

        assertThat(exchange.getResponse().getStatusCode()).isEqualTo(HttpStatus.UNAUTHORIZED);
    }

    @Test
    void nullTenantIdDefaultsToZero() {
        GatewayFilter filter = filterFactory.apply(new JwtAuthenticationGatewayFilterFactory.Config());

        LoginUser loginUser = new LoginUser();
        loginUser.setUserId(1L);
        loginUser.setUsername("user");
        loginUser.setTenantId(null);

        MockServerHttpRequest request = MockServerHttpRequest
                .get("/api/v1/agents")
                .header(HttpHeaders.AUTHORIZATION, "Bearer tok")
                .build();
        MockServerWebExchange exchange = MockServerWebExchange.from(request);
        GatewayFilterChain chain = mock(GatewayFilterChain.class);
        when(chain.filter(any())).thenReturn(Mono.empty());
        when(jwtUtil.validateToken("tok")).thenReturn(true);
        when(jwtUtil.parseTokenToLoginUser("tok")).thenReturn(loginUser);
        when(stringRedisTemplate.opsForValue()).thenReturn(redisValues);

        StepVerifier.create(filter.filter(exchange, chain))
                .verifyComplete();

        assertThat(forwardedHeaders(chain).getFirst("X-Tenant-Id")).isEqualTo("0");
    }

    private HttpHeaders forwardedHeaders(GatewayFilterChain chain) {
        ArgumentCaptor<ServerWebExchange> exchange = ArgumentCaptor.forClass(ServerWebExchange.class);
        verify(chain).filter(exchange.capture());
        return exchange.getValue().getRequest().getHeaders();
    }
}
