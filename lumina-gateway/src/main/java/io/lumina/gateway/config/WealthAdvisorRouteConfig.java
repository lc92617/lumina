package io.lumina.gateway.config;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import io.lumina.common.core.R;
import io.lumina.gateway.client.WealthAppGrantClient;
import io.lumina.gateway.client.WealthAppGrantClient.Grant;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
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

import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.Base64;
import java.util.List;
import java.util.Map;
import java.util.Set;

@Configuration
@ConditionalOnProperty(name = "WEALTH_ADVISOR_ENABLED", havingValue = "true")
public class WealthAdvisorRouteConfig {
    static final String API_PREFIX = "/wealth-advisor/api";
    private static final String PERMISSION_PREFIX = "wealth:app:";
    private static final String PILOT_TAB = "wealth-pilot";
    private static final String PILOT_API_PATH = "/" + PILOT_TAB;
    private static final String PILOT_UI_PATH = PILOT_API_PATH + "/ui";
    private static final String PILOT_SESSION_PATH = PILOT_API_PATH + "/session";
    private static final String PILOT_SESSION_COOKIE = "wealth_pilot_session";
    private static final String PILOT_UI_HEADER = "X-Wealth-Pilot-Ui";
    private static final Set<String> CHAT_TABS = Set.of("fund-qa", "wealth-kb", "research", "wealth-advisor");
    private static final Set<String> TABS = Set.of(
            "agent", "fund-qa", "wealth-kb", "research", "wealth-advisor", "fear-greed", PILOT_TAB);

    @Bean
    RouteLocator wealthAdvisorRoutes(RouteLocatorBuilder builder, WealthAppGrantClient grants, ObjectMapper json,
                                    @Value("${WEALTH_ADVISOR_API_URI:http://wealth-advisor-backend:8002}") URI apiUri,
                                    @Value("${WEALTH_ADVISOR_AGENT_URI:http://wealth-advisor-agent-server:8003}") URI agentUri,
                                    @Value("${WEALTH_ADVISOR_PROXY_KEY:}") String proxyKey,
                                    @Value("${WEALTH_ADVISOR_ORIGIN:}") String publicOrigin,
                                    @Value("${WEALTH_PILOT_ENABLED:false}") boolean pilotEnabled,
                                    @Value("${WEALTH_PILOT_URI:http://wealth-pilot:9528}") URI pilotUri,
                                    @Value("${WEALTH_PILOT_PROXY_KEY:}") String pilotProxyKey,
                                    @Value("${WEALTH_PILOT_TENANT_ID:-1}") long pilotTenantId) {
        if (!proxyKey.matches("[!-~]{32,}")) {
            throw new IllegalArgumentException("WEALTH_ADVISOR_PROXY_KEY must have at least 32 characters");
        }
        if (pilotEnabled && (!pilotProxyKey.matches("[!-~]{32,}") || pilotProxyKey.equals(proxyKey) || pilotTenantId < 0)) {
            throw new IllegalArgumentException("Wealth Pilot requires its own proxy key of at least 32 characters and a tenant ID");
        }
        GatewayFilter authorization = (exchange, chain) -> {
            var request = exchange.getRequest();
            String path = request.getURI().getRawPath().substring(API_PREFIX.length());
            HttpMethod method = request.getMethod();
            Rule rule = ruleFor(method, path);
            if (rule == null) {
                return reject(exchange, HttpStatus.NOT_FOUND);
            }

            boolean pilotPage = path.startsWith(PILOT_UI_PATH + "/");
            boolean pilotSession = path.equals(PILOT_SESSION_PATH);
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
                List<String> tabs = allowedTabs(grant, pilotEnabled, pilotTenantId);
                if (!rule.permits(tabs, grant.administrator())) {
                    return reject(exchange, HttpStatus.FORBIDDEN);
                }
                if (path.equals("/access")) {
                    return writeAccess(exchange, json, grant, tabs);
                }

                if (pilotSession) {
                    return writePilotSession(exchange, accessToken, publicOrigin.startsWith("https://"));
                }

                boolean pilotRequest = path.startsWith(PILOT_API_PATH + "/");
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
        if (pilotEnabled) {
            routes.route("wealth-pilot-ui", route -> route.order(-12)
                    .path(API_PREFIX + PILOT_UI_PATH + "/**")
                    .filters(filters -> filters.filter(authorization).stripPrefix(4))
                    .metadata(Map.of("response-timeout", -1)).uri(pilotUri));
            routes.route("wealth-pilot-api", route -> route.order(-11).path(API_PREFIX + PILOT_API_PATH + "/**")
                    .filters(filters -> filters.filter(authorization).stripPrefix(3))
                    .metadata(Map.of("response-timeout", -1)).uri(pilotUri));
        }
        return routes.route("wealth-advisor-agent", route -> route.order(-10).path(API_PREFIX + "/agent/**")
                        .filters(filters -> filters.filter(authorization).stripPrefix(1))
                        .metadata(Map.of("response-timeout", -1)).uri(agentUri))
                .route("wealth-advisor-api", route -> route.order(-9).path(API_PREFIX, API_PREFIX + "/**")
                        .filters(filters -> filters.filter(authorization).stripPrefix(1))
                        .metadata(Map.of("response-timeout", -1)).uri(apiUri))
                .build();
    }

    static List<String> allowedTabs(Grant grant, boolean pilotEnabled, long pilotTenantId) {
        return grant.permissions().stream()
                .filter(code -> code.startsWith(PERMISSION_PREFIX))
                .map(code -> code.substring(PERMISSION_PREFIX.length()))
                .filter(TABS::contains)
                .filter(tab -> !PILOT_TAB.equals(tab) || (pilotEnabled && grant.tenantId() == pilotTenantId))
                .distinct().toList();
    }

    static Rule ruleFor(HttpMethod method, String path) {
        if (HttpMethod.POST.equals(method) && path.equals(PILOT_SESSION_PATH)) {
            return new Rule(Set.of(PILOT_TAB), false);
        }
        if (path.startsWith(PILOT_UI_PATH + "/")) {
            String uiPath = path.substring(PILOT_UI_PATH.length());
            if ((HttpMethod.GET.equals(method) && (uiPath.matches("/(?:chat/?)?")
                    || uiPath.matches("/static/(?:css|images|js|vendor)/[A-Za-z0-9_.-]+")))
                    || (HttpMethod.HEAD.equals(method)
                    && uiPath.matches("/static/(?:css|images|js|vendor)/[A-Za-z0-9_.-]+"))) {
                return new Rule(Set.of(PILOT_TAB), false);
            }
            return pilotRule(method, uiPath.replaceFirst("/$", ""));
        }
        if (path.startsWith(PILOT_API_PATH + "/")) {
            return pilotRule(method, path.substring(PILOT_API_PATH.length()));
        }
        if (HttpMethod.GET.equals(method) && path.equals("/access")) {
            return new Rule(TABS, false);
        }
        if (HttpMethod.POST.equals(method) && (path.equals("/agent/chat") || path.equals("/agent/chat/stop")
                || path.equals("/v1/finance-data"))) {
            return new Rule(Set.of("agent"), false);
        }
        if ((HttpMethod.GET.equals(method) && path.equals("/v1/integrations"))
                || (HttpMethod.GET.equals(method) && path.equals("/v1/integrations/export"))
                || (HttpMethod.POST.equals(method) && path.matches("/agent/integrations/(?:test|cache/refresh)"))
                || (HttpMethod.POST.equals(method) && path.matches("/v1/integrations/[A-Za-z0-9_.-]+/test-result"))
                || (Set.of(HttpMethod.POST, HttpMethod.PUT, HttpMethod.PATCH, HttpMethod.DELETE).contains(method)
                    && path.matches("/v1/integrations(?:/[A-Za-z0-9_.-]+(?:/enabled)?)?"))) {
            return new Rule(Set.of("agent"), true);
        }
        for (String tab : CHAT_TABS) {
            String endpoint = "/v1/" + tab;
            if ((HttpMethod.POST.equals(method) && path.equals(endpoint))
                    || (HttpMethod.GET.equals(method) && path.equals(endpoint + "/stream"))) {
                return new Rule(Set.of(tab), false);
            }
        }
        if ((HttpMethod.GET.equals(method) && path.matches("/v1/conversations(?:/[A-Za-z0-9_.-]+)?"))
                || (HttpMethod.DELETE.equals(method) && path.matches("/v1/conversations/[A-Za-z0-9_.-]+"))) {
            return new Rule(CHAT_TABS, false);
        }
        if (HttpMethod.GET.equals(method) && path.matches("/v1/reports(?:/[0-9]+)?")) {
            return new Rule(Set.of("research"), false);
        }
        if (Set.of(HttpMethod.GET, HttpMethod.POST, HttpMethod.PUT, HttpMethod.DELETE).contains(method)
                && path.matches("/v1/customers(?:/[A-Za-z0-9_.-]+)?")) {
            return new Rule(Set.of("wealth-advisor"), false);
        }
        if (HttpMethod.GET.equals(method)
                && path.matches("/v1/fear-greed/(?:list|latest|[0-9]{4}-[0-9]{2}-[0-9]{2}(?:/(?:html|csv))?)")) {
            return new Rule(Set.of("fear-greed"), false);
        }
        if (HttpMethod.POST.equals(method) && path.matches("/v1/fear-greed/(?:upload-generate|push-wework)")) {
            return new Rule(Set.of("fear-greed"), true);
        }
        return null;
    }

    private static Rule pilotRule(HttpMethod method, String path) {
        boolean registered = switch (method.name()) {
            case "GET" -> path.matches("/(?:api/(?:workspace|search|stock-info/[A-Za-z0-9.]+|quote/[A-Za-z0-9.]+|historical-price/[A-Za-z0-9.]+/[0-9-]+)"
                    + "|portfolio/shadow/curve/[0-9]+|diagnosis/report/[A-Za-z0-9.]+"
                    + "|diagnosis/api/(?:search-stock|performance/[A-Za-z0-9.]+|report-ai/[a-z-]+/[A-Za-z0-9.]+)"
                    + "|chat/api/history|profile|fund|feedback|strategy|admin/usage)");
            case "POST" -> path.matches("/(?:api/usage/event|portfolio/(?:add|(?:delete|edit)/[0-9]+|diagnosis(?:/quick)?"
                    + "|shadow/(?:activate|deactivate|update_grid|update_symbol)/[0-9]+|customer-profile)"
                    + "|diagnosis/api/(?:calc-(?:tech|fund|risk|report)/[A-Za-z0-9.]+|complete-llm/[A-Za-z0-9.]+|report-ai/[a-z-]+/[A-Za-z0-9.]+)"
                    + "|chat/api/(?:send_stream|clear)|profile/(?:update_pref|generate)|fund/(?:mock_trades|mock_million_portfolio|clear_portfolio)"
                    + "|feedback/(?:submit|summarize)|strategy/(?:update|sync))");
            default -> false;
        };
        return registered ? new Rule(Set.of(PILOT_TAB), false) : null;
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

    record Rule(Set<String> tabs, boolean administrator) {
        boolean permits(List<String> allowedTabs, boolean isAdministrator) {
            return (!administrator || isAdministrator) && allowedTabs.stream().anyMatch(tabs::contains);
        }
    }
}
