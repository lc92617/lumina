package io.lumina.gateway.config;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import io.lumina.common.core.R;
import io.lumina.gateway.client.WealthAppGrantClient;
import io.lumina.gateway.client.WealthAppGrantClient.Grant;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.cloud.gateway.filter.GatewayFilter;
import org.springframework.cloud.gateway.route.RouteLocator;
import org.springframework.cloud.gateway.route.builder.RouteLocatorBuilder;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseCookie;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.web.server.ServerWebExchange;
import reactor.core.publisher.Mono;

import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.Base64;
import java.util.List;
import java.util.Map;
import java.util.Set;

@Configuration
@ConditionalOnProperty(name = "WEALTH_ADVISOR_ENABLED", havingValue = "true")
@EnableConfigurationProperties(WealthAdvisorRouteProperties.class)
public class WealthAdvisorRouteConfig {
    static final String API_PREFIX = "/wealth-advisor/api";
    private static final String PERMISSION_PREFIX = "wealth:app:";
    private static final String PILOT_TAB = "wealth-pilot";
    private static final String PILOT_API_PATH = "/" + PILOT_TAB;
    private static final String PILOT_UI_PATH = PILOT_API_PATH + "/ui";
    private static final String PILOT_SESSION_PATH = PILOT_API_PATH + "/session";
    private static final String PILOT_SESSION_COOKIE = "wealth_pilot_session";
    private static final String PILOT_UI_HEADER = "X-Wealth-Pilot-Ui";
    private static final Set<String> TABS = Set.of(
            "agent", "fund-qa", "wealth-kb", "research", "wealth-advisor", "fear-greed", PILOT_TAB);

    @Bean
    RouteLocator wealthAdvisorRoutes(RouteLocatorBuilder builder, WealthAppGrantClient grants, ObjectMapper json,
                                    WealthAdvisorRouteProperties properties,
                                    @Value("${WEALTH_ADVISOR_PROXY_KEY:}") String proxyKey,
                                    @Value("${WEALTH_ADVISOR_ORIGIN:}") String publicOrigin,
                                    @Value("${WEALTH_PILOT_ENABLED:false}") boolean pilotEnabled,
                                    @Value("${WEALTH_PILOT_PROXY_KEY:}") String pilotProxyKey) {
        if (!proxyKey.matches("[!-~]{32,}")) {
            throw new IllegalArgumentException("WEALTH_ADVISOR_PROXY_KEY must have at least 32 characters");
        }
        if (pilotEnabled && (!pilotProxyKey.matches("[!-~]{32,}") || pilotProxyKey.equals(proxyKey))) {
            throw new IllegalArgumentException("Wealth Pilot requires its own proxy key of at least 32 characters");
        }
        GatewayFilter authorization = (exchange, chain) -> {
            var request = exchange.getRequest();
            String rawPath = request.getURI().getRawPath();
            if (!rawPath.equals(API_PREFIX) && !rawPath.startsWith(API_PREFIX + "/")) {
                return reject(exchange, HttpStatus.NOT_FOUND);
            }
            String path = rawPath.substring(API_PREFIX.length());
            HttpMethod method = request.getMethod();
            boolean pilotRequest = path.startsWith(PILOT_API_PATH + "/");
            boolean pilotSession = path.equals(PILOT_SESSION_PATH);
            boolean accessRequest = path.equals("/access");
            if ((pilotRequest && !pilotEnabled)
                    || (pilotSession && !HttpMethod.POST.equals(method))
                    || (accessRequest && !HttpMethod.GET.equals(method))) {
                return reject(exchange, HttpStatus.NOT_FOUND);
            }

            boolean pilotPage = path.startsWith(PILOT_UI_PATH + "/");
            String fetchSite = request.getHeaders().getFirst("Sec-Fetch-Site");
            boolean readOnly = HttpMethod.GET.equals(method) || HttpMethod.HEAD.equals(method);
            if (pilotPage && ("cross-site".equals(fetchSite) || "same-site".equals(fetchSite)
                    || (!readOnly && !"same-origin".equals(fetchSite)))) {
                return reject(exchange, HttpStatus.FORBIDDEN);
            }
            String authorizationHeader = request.getHeaders().getFirst(HttpHeaders.AUTHORIZATION);
            String token = authorizationHeader != null && authorizationHeader.startsWith("Bearer ")
                    ? authorizationHeader.substring(7) : null;
            if (token == null && pilotPage) {
                var cookie = request.getCookies().getFirst(PILOT_SESSION_COOKIE);
                token = cookie == null ? null : cookie.getValue();
            }
            if (token == null || token.isBlank()) {
                return reject(exchange, HttpStatus.UNAUTHORIZED);
            }
            String accessToken = token;
            return grants.load(accessToken).flatMap(grant -> {
                List<String> tabs = allowedTabs(grant, pilotEnabled);
                if (tabs.isEmpty() || (pilotRequest && !tabs.contains(PILOT_TAB))) {
                    return reject(exchange, HttpStatus.FORBIDDEN);
                }
                if (accessRequest) {
                    return writeAccess(exchange, json, grant, tabs);
                }

                if (pilotSession) {
                    return writePilotSession(exchange, accessToken, publicOrigin.startsWith("https://"));
                }

                var forwarded = request.mutate().headers(headers -> {
                    headers.remove("X-API-Key");
                    headers.remove(HttpHeaders.COOKIE);
                    headers.remove("X-Roles");
                    headers.remove("X-Permissions");
                    headers.set("X-Wealth-Advisor-Proxy-Key", proxyKey);
                    headers.set("X-User-Id", grant.userId().toString());
                    headers.set("X-Tenant-Id", grant.tenantId().toString());
                    headers.set("X-Wealth-Advisor-Tabs", String.join(",", tabs));
                    headers.set("X-Wealth-Advisor-Admin", Boolean.toString(grant.administrator()));
                    headers.remove("X-Username");
                    headers.remove("X-Wealth-Proxy-Key");
                    headers.remove("X-Wealth-Username");
                    headers.remove(PILOT_UI_HEADER);
                    if (pilotPage) {
                        headers.set(PILOT_UI_HEADER, "true");
                    }
                    if (pilotRequest) {
                        headers.remove("X-Wealth-Advisor-Proxy-Key");
                        headers.set("X-Wealth-Proxy-Key", pilotProxyKey);
                        headers.set("X-Wealth-Username", Base64.getEncoder().encodeToString(
                                grant.username().getBytes(StandardCharsets.UTF_8)));
                    }
                    if (path.startsWith("/agent/")) {
                        headers.set(HttpHeaders.AUTHORIZATION, authorizationHeader);
                    } else {
                        headers.remove(HttpHeaders.AUTHORIZATION);
                    }
                }).build();
                exchange.getResponse().getHeaders().setCacheControl("no-store");
                return chain.filter(exchange.mutate().request(forwarded).build());
            }).onErrorResume(ResponseStatusException.class, error -> {
                HttpStatus status = HttpStatus.resolve(error.getStatusCode().value());
                return exchange.getResponse().isCommitted() || status == null
                        ? Mono.error(error) : reject(exchange, status);
            });
        };

        var routes = builder.routes();
        for (var route : properties.routes()) {
            if (!route.requiresPilot() || pilotEnabled) {
                routes.route(route.id(), spec -> spec.order(route.order())
                        .path(route.paths().toArray(String[]::new))
                        .filters(filters -> filters.filter(authorization).stripPrefix(route.stripPrefix()))
                        .metadata(Map.of("response-timeout", route.responseTimeout()))
                        .uri(route.uri()));
            }
        }
        return routes.build();
    }

    static List<String> allowedTabs(Grant grant, boolean pilotEnabled) {
        return grant.permissions().stream()
                .filter(code -> code.startsWith(PERMISSION_PREFIX))
                .map(code -> code.substring(PERMISSION_PREFIX.length()))
                .filter(TABS::contains)
                .filter(tab -> pilotEnabled || !PILOT_TAB.equals(tab))
                .distinct().toList();
    }

    private Mono<Void> writePilotSession(ServerWebExchange exchange, String accessToken, boolean publicHttps) {
        var request = exchange.getRequest();
        boolean secure = publicHttps || "https".equalsIgnoreCase(request.getURI().getScheme())
                || "https".equalsIgnoreCase(request.getHeaders().getFirst("X-Forwarded-Proto"));
        var cookie = ResponseCookie.from(PILOT_SESSION_COOKIE, accessToken)
                .path(API_PREFIX + PILOT_UI_PATH + "/")
                .httpOnly(true)
                .maxAge(Duration.ofMinutes(10))
                .secure(secure)
                .sameSite("Strict")
                .build();
        var response = exchange.getResponse();
        response.addCookie(cookie);
        response.setStatusCode(HttpStatus.NO_CONTENT);
        response.getHeaders().setCacheControl("no-store");
        return response.setComplete();
    }

    private Mono<Void> writeAccess(ServerWebExchange exchange, ObjectMapper json, Grant grant, List<String> tabs) {
        try {
            byte[] body = json.writeValueAsBytes(R.success(Map.of(
                    "userId", grant.userId().toString(), "tenantId", grant.tenantId().toString(),
                    "username", grant.username(), "tabs", tabs, "administrator", grant.administrator())));
            var response = exchange.getResponse();
            response.getHeaders().setContentType(MediaType.APPLICATION_JSON);
            response.getHeaders().setCacheControl("no-store");
            return response.writeWith(Mono.just(response.bufferFactory().wrap(body)));
        } catch (JsonProcessingException error) {
            return reject(exchange, HttpStatus.INTERNAL_SERVER_ERROR);
        }
    }

    private Mono<Void> reject(ServerWebExchange exchange, HttpStatus status) {
        exchange.getResponse().setStatusCode(status);
        exchange.getResponse().getHeaders().setCacheControl("no-store");
        return exchange.getResponse().setComplete();
    }
}
