package io.lumina.gateway.client;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Component;
import org.springframework.web.reactive.function.client.WebClient;
import org.springframework.web.reactive.function.client.WebClientResponseException;
import org.springframework.web.server.ResponseStatusException;
import reactor.core.publisher.Mono;

import java.time.Duration;
import java.util.List;

@Slf4j
@Component
@ConditionalOnProperty(name = "WEALTH_ADVISOR_ENABLED", havingValue = "true")
public class WealthAppGrantClient {
    private final WebClient webClient;

    public WealthAppGrantClient(WebClient.Builder loadBalancedWebClientBuilder,
                               @Value("${lumina.wealth-advisor.base-service:http://lumina-business-base}") String baseServiceUrl) {
        this.webClient = loadBalancedWebClientBuilder.baseUrl(baseServiceUrl).build();
    }

    public Mono<Grant> load(String token) {
        return webClient.get().uri("/api/v1/base/auth/apps/wealth-advisor/grant")
                .headers(headers -> headers.setBearerAuth(token))
                .retrieve().bodyToMono(GrantResponse.class)
                .timeout(Duration.ofSeconds(4))
                .flatMap(response -> {
                    if (response.code() == 401 || response.code() == 403) {
                        return Mono.error(new ResponseStatusException(HttpStatus.valueOf(response.code())));
                    }
                    Grant grant = response.data();
                    if (response.code() != 200 || grant == null || grant.userId() == null
                            || grant.tenantId() == null || grant.permissions() == null || grant.username() == null) {
                        return Mono.error(new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE));
                    }
                    return Mono.just(grant);
                })
                .switchIfEmpty(Mono.error(new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE)))
                .onErrorMap(error -> {
                    if (error instanceof ResponseStatusException) {
                        return error;
                    }
                    if (error instanceof WebClientResponseException response
                            && (response.getStatusCode().value() == 401 || response.getStatusCode().value() == 403)) {
                        return new ResponseStatusException(response.getStatusCode());
                    }
                    log.warn("财富工作台授权查询失败: {}", error.getClass().getSimpleName());
                    return new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE);
                });
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    record GrantResponse(int code, Grant data) {
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record Grant(Long tenantId, Long userId, String username, List<String> permissions, boolean administrator) {
    }
}
