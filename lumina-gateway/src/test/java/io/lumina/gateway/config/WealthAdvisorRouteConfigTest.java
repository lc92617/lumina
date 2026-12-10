package io.lumina.gateway.config;

import io.lumina.gateway.client.WealthAppGrantClient;
import io.lumina.gateway.client.WealthAppGrantClient.Grant;
import io.netty.buffer.Unpooled;
import org.junit.jupiter.api.Test;
import org.springframework.boot.WebApplicationType;
import org.springframework.boot.autoconfigure.EnableAutoConfiguration;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.boot.web.reactive.context.ReactiveWebServerApplicationContext;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Import;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpMethod;
import org.springframework.web.reactive.function.client.WebClient;
import reactor.core.publisher.Flux;
import reactor.core.publisher.Mono;
import reactor.core.publisher.Sinks;
import reactor.netty.http.server.HttpServer;
import reactor.test.StepVerifier;

import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;

import static io.lumina.gateway.config.WealthAdvisorRouteConfig.allowedTabs;
import static io.lumina.gateway.config.WealthAdvisorRouteConfig.ruleFor;
import static org.assertj.core.api.Assertions.assertThat;

class WealthAdvisorRouteConfigTest {
    @Test
    void requiresTheTabForStreamingAndInternalToolCalls() {
        var agentTabs = List.of("agent");
        assertThat(ruleFor(HttpMethod.POST, "/agent/chat").permits(agentTabs, false)).isTrue();
        assertThat(ruleFor(HttpMethod.POST, "/v1/fund-qa").permits(agentTabs, false)).isFalse();
        assertThat(ruleFor(HttpMethod.GET, "/v1/research/stream").permits(agentTabs, false)).isFalse();
        assertThat(ruleFor(HttpMethod.GET, "/v1/research/stream").permits(List.of("research"), false)).isTrue();
        assertThat(ruleFor(HttpMethod.GET, "/v1/reports/17").permits(List.of("research"), false)).isTrue();
    }

    @Test
    void rejectsLegacyAndInternalEndpointsAndRequiresAdministratorForWrites() {
        assertThat(ruleFor(HttpMethod.POST, "/fund-qa")).isNull();
        assertThat(ruleFor(HttpMethod.POST, "/v1/auth/login")).isNull();
        assertThat(ruleFor(HttpMethod.GET, "/agent/sessions")).isNull();
        assertThat(ruleFor(HttpMethod.GET, "/v1/fear-greed/latest").permits(List.of("fear-greed"), false)).isTrue();
        assertThat(ruleFor(HttpMethod.POST, "/v1/fear-greed/push-wework").permits(List.of("fear-greed"), false)).isFalse();
        assertThat(ruleFor(HttpMethod.POST, "/v1/fear-greed/push-wework").permits(List.of("fear-greed"), true)).isTrue();
    }

    @Test
    void exposesPilotTabOnlyForItsConfiguredTenant() {
        var grant = new Grant(5L, 8L, "advisor", List.of(
                "wealth:app:research", "wealth:app:wealth-pilot", "wealth:app:access", "wealth:app:unknown"), false);
        assertThat(allowedTabs(grant, true, 5L)).containsExactly("research", "wealth-pilot");
        assertThat(allowedTabs(grant, false, 5L)).containsExactly("research");
        assertThat(allowedTabs(grant, true, 0L)).containsExactly("research");
        assertThat(ruleFor(HttpMethod.GET, "/access").permits(List.of("wealth-pilot"), false)).isTrue();
    }

    @Test
    void forwardsAuthorizedRequestsAndChecksRevocationWithTheSameBearer() {
        String proxyKey = "advisor-gateway-test-key-123456789";
        AtomicBoolean authorized = new AtomicBoolean(true);
        var upstream = HttpServer.create().port(0).handle((request, response) -> {
            if (request.uri().equals("/api/v1/base/auth/apps/wealth-advisor/grant")) {
                assertThat(request.requestHeaders().get(HttpHeaders.AUTHORIZATION)).isEqualTo("Bearer same-token");
                String permission = authorized.get() ? "\"wealth:app:research\"" : "";
                String grant = """
                        {"code":200,"data":{"tenantId":5,"userId":8,"username":"advisor","permissions":[%s]}}
                        """.formatted(permission);
                return response.header(HttpHeaders.CONTENT_TYPE, "application/json").sendString(Mono.just(grant));
            }
            boolean expected = request.uri().equals("/api/v1/research/stream")
                    && proxyKey.equals(request.requestHeaders().get("X-Wealth-Advisor-Proxy-Key"))
                    && "8".equals(request.requestHeaders().get("X-User-Id"))
                    && "5".equals(request.requestHeaders().get("X-Tenant-Id"))
                    && !request.requestHeaders().contains(HttpHeaders.AUTHORIZATION);
            return response.status(expected ? 200 : 500).sendString(Mono.just("data: test\n\n"));
        }).bindNow();
        String upstreamUrl = "http://127.0.0.1:" + upstream.port();
        try (var context = new SpringApplicationBuilder(AdvisorGateway.class)
                .web(WebApplicationType.REACTIVE)
                .run("--spring.config.name=wealth-advisor-test", "--server.port=0",
                        "--spring.main.banner-mode=off", "--spring.cloud.discovery.enabled=false",
                        "--spring.cloud.nacos.discovery.enabled=false", "--spring.cloud.nacos.config.enabled=false",
                        "--WEALTH_ADVISOR_ENABLED=true", "--WEALTH_ADVISOR_PROXY_KEY=" + proxyKey,
                        "--WEALTH_ADVISOR_API_URI=" + upstreamUrl,
                        "--lumina.wealth-advisor.base-service=" + upstreamUrl)) {
            int port = ((ReactiveWebServerApplicationContext) context).getWebServer().getPort();
            WebClient browser = WebClient.create("http://127.0.0.1:" + port);
            String stream = "/wealth-advisor/api/v1/research/stream";
            assertThat(browser.get().uri(stream)
                    .exchangeToMono(response -> Mono.just(response.statusCode().value()))
                    .block(Duration.ofSeconds(5))).isEqualTo(401);
            assertThat(browser.get().uri("/wealth-advisor/api/access")
                    .headers(headers -> headers.setBearerAuth("same-token"))
                    .retrieve().bodyToMono(String.class)
                    .block(Duration.ofSeconds(5))).contains("\"code\":200", "\"tabs\":[\"research\"]");
            assertThat(browser.get().uri(stream).headers(headers -> headers.setBearerAuth("same-token"))
                    .header("X-User-Id", "99")
                    .header("X-Wealth-Advisor-Proxy-Key", "forged")
                    .retrieve().bodyToMono(String.class)
                    .block(Duration.ofSeconds(5))).contains("data: test");

            authorized.set(false);
            assertThat(browser.get().uri(stream).headers(headers -> headers.setBearerAuth("same-token"))
                    .exchangeToMono(response -> Mono.just(response.statusCode().value()))
                    .block(Duration.ofSeconds(5))).isEqualTo(403);
        } finally {
            upstream.disposeNow();
        }
    }

    @Test
    void forwardsPilotStreamingUnderTheWorkspaceBearerGrant() {
        String proxyKey = "advisor-gateway-test-key-123456789";
        String pilotKey = "pilot-gateway-test-secret-01234567";
        AtomicBoolean granted = new AtomicBoolean(true);
        Sinks.Empty<Void> releaseSecondChunk = Sinks.empty();
        var upstream = HttpServer.create().port(0).handle((request, response) -> {
            if (request.uri().startsWith("/api/v1/base/auth/")) {
                String code = granted.get() ? "wealth:app:wealth-pilot" : "wealth:app:research";
                return response.header(HttpHeaders.CONTENT_TYPE, "application/json").sendString(Mono.just("""
                        {"code":200,"data":{"tenantId":5,"userId":5147483649,"username":"投顾","permissions":["%s"]}}
                        """.formatted(code)));
            }
            if ("/".equals(request.uri()) || "/static/css/report-redesign.css".equals(request.uri())) {
                boolean accepted = pilotKey.equals(request.requestHeaders().get("X-Wealth-Proxy-Key"))
                        && "true".equals(request.requestHeaders().get("X-Wealth-Pilot-Ui"))
                        && !request.requestHeaders().contains(HttpHeaders.COOKIE)
                        && !request.requestHeaders().contains(HttpHeaders.AUTHORIZATION);
                return response.status(accepted ? 200 : 500).send();
            }
            boolean accepted = "/chat/api/send_stream".equals(request.uri())
                    && pilotKey.equals(request.requestHeaders().get("X-Wealth-Proxy-Key"))
                    && "5147483649".equals(request.requestHeaders().get("X-User-Id"))
                    && "5".equals(request.requestHeaders().get("X-Tenant-Id"))
                    && "5oqV6aG+".equals(request.requestHeaders().get("X-Wealth-Username"))
                    && !request.requestHeaders().contains(HttpHeaders.COOKIE)
                    && !request.requestHeaders().contains(HttpHeaders.AUTHORIZATION);
            if (!accepted) {
                return response.status(500).send();
            }
            return response.header(HttpHeaders.CONTENT_TYPE, "application/x-ndjson").sendGroups(Flux.just(
                    Mono.fromSupplier(() -> Unpooled.copiedBuffer("{\"type\":\"chunk\",\"text\":\"first\"}\n", StandardCharsets.UTF_8)),
                    releaseSecondChunk.asMono().then(Mono.fromSupplier(
                            () -> Unpooled.copiedBuffer("{\"type\":\"chunk\",\"text\":\"second\"}\n", StandardCharsets.UTF_8)))));
        }).bindNow();
        String upstreamUrl = "http://127.0.0.1:" + upstream.port();
        try (var context = new SpringApplicationBuilder(AdvisorGateway.class)
                .web(WebApplicationType.REACTIVE)
                .run("--spring.config.name=wealth-advisor-pilot-test", "--server.port=0",
                        "--spring.main.banner-mode=off", "--spring.cloud.discovery.enabled=false",
                        "--spring.cloud.nacos.discovery.enabled=false", "--spring.cloud.nacos.config.enabled=false",
                        "--WEALTH_ADVISOR_ENABLED=true", "--WEALTH_ADVISOR_PROXY_KEY=" + proxyKey,
                        "--WEALTH_PILOT_ENABLED=true", "--WEALTH_PILOT_PROXY_KEY=" + pilotKey,
                        "--WEALTH_PILOT_TENANT_ID=5", "--WEALTH_PILOT_URI=" + upstreamUrl,
                        "--lumina.wealth-advisor.base-service=" + upstreamUrl)) {
            int port = ((ReactiveWebServerApplicationContext) context).getWebServer().getPort();
            WebClient browser = WebClient.create("http://127.0.0.1:" + port);
            String path = "/wealth-advisor/api/wealth-pilot/chat/api/send_stream";
            assertThat(browser.post().uri(path).cookie("stockpit_token", "old")
                    .exchangeToMono(result -> Mono.just(result.statusCode().value()))
                    .block(Duration.ofSeconds(5))).isEqualTo(401);
            var stream = browser.post().uri(path).headers(headers -> headers.setBearerAuth("same-token"))
                    .header("X-Wealth-Proxy-Key", "forged").header("X-User-Id", "99")
                    .cookie("stockpit_token", "old").retrieve().bodyToFlux(String.class);
            StepVerifier.create(stream)
                    .assertNext(first -> {
                        assertThat(first).contains("first");
                        releaseSecondChunk.tryEmitEmpty();
                    })
                    .assertNext(second -> assertThat(second).contains("second"))
                    .expectComplete()
                    .verify(Duration.ofSeconds(5));
            String ui = "/wealth-advisor/api/wealth-pilot/ui/";
            String cookieName = "wealth_pilot_session";
            assertThat(browser.get().uri(ui).exchangeToMono(result -> Mono.just(result.statusCode().value()))
                    .block(Duration.ofSeconds(5))).isEqualTo(401);
            var session = browser.post().uri("/wealth-advisor/api/wealth-pilot/session")
                    .headers(headers -> headers.setBearerAuth("same-token"))
                    .exchangeToMono(result -> {
                        assertThat(result.statusCode().value()).isEqualTo(204);
                        return Mono.just(result.cookies().getFirst(cookieName));
                    }).block(Duration.ofSeconds(5));
            assertThat(session).isNotNull();
            assertThat(session.getPath()).isEqualTo(ui);
            assertThat(session.isHttpOnly()).isTrue();
            assertThat(session.getSameSite()).isEqualTo("Strict");
            for (String resource : List.of(ui, ui + "static/css/report-redesign.css")) {
                assertThat(browser.get().uri(resource).cookie(cookieName, session.getValue())
                        .exchangeToMono(result -> Mono.just(result.statusCode().value()))
                        .block(Duration.ofSeconds(5))).isEqualTo(200);
            }
            assertThat(browser.post().uri(ui + "portfolio/add").cookie(cookieName, session.getValue())
                    .header("Sec-Fetch-Site", "same-site")
                    .exchangeToMono(result -> Mono.just(result.statusCode().value()))
                    .block(Duration.ofSeconds(5))).isEqualTo(403);
            granted.set(false);
            assertThat(browser.get().uri(ui).cookie(cookieName, session.getValue())
                    .exchangeToMono(result -> Mono.just(result.statusCode().value()))
                    .block(Duration.ofSeconds(5))).isEqualTo(403);
            assertThat(browser.post().uri(path).headers(headers -> headers.setBearerAuth("same-token"))
                    .exchangeToMono(result -> Mono.just(result.statusCode().value()))
                    .block(Duration.ofSeconds(5))).isEqualTo(403);
            assertThat(ruleFor(HttpMethod.POST, "/wealth-pilot/auth/lumina")).isNull();
        } finally {
            upstream.disposeNow();
        }
    }

    @Configuration
    @EnableAutoConfiguration
    @Import({WealthAdvisorRouteConfig.class, WealthAppGrantClient.class})
    static class AdvisorGateway {
    }
}
