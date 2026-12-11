package io.lumina.gateway.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

import java.net.URI;
import java.util.List;

/**
 * 财富工作台在 Nacos 中配置的路由定义。
 */
@ConfigurationProperties("lumina.wealth-advisor")
public record WealthAdvisorRouteProperties(List<Route> routes) {

    public WealthAdvisorRouteProperties {
        if (routes == null || routes.isEmpty()) {
            throw new IllegalArgumentException("配置缺少 lumina.wealth-advisor.routes");
        }
    }

    public record Route(String id, int order, List<String> paths, URI uri, int stripPrefix, long responseTimeout,
                        boolean requiresPilot) {
    }
}
