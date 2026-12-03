package io.lumina.agent.security;

import org.junit.jupiter.api.Test;

import java.lang.reflect.Field;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/**
 * {@link ExternalEndpointGuard} 出站防护单测
 *
 * <p>核心性质：解析与校验发生在同一次 resolve 内（连接时权威校验），
 * DNS rebinding 无法在校验与连接之间插入第二次解析。
 *
 * @author Lumina Team
 * @since 3.15.0
 */
class ExternalEndpointGuardTest {

    private final ExternalEndpointGuard guard = new ExternalEndpointGuard();

    @Test
    void resolveRejectsPrivateAddressAtConnectTime() {
        ExternalEndpointGuard.ValidatingDnsResolver resolver = guard.new ValidatingDnsResolver();
        // localhost 解析到 127.0.0.1/::1，无网络依赖
        assertThatThrownBy(() -> resolver.resolve("localhost"))
                .isInstanceOf(java.net.UnknownHostException.class)
                .hasMessageContaining("SSRF");
    }

    @Test
    void resolveAllowsPrivateWhenExplicitlyEnabled() throws Exception {
        setAllowPrivateHosts(true);
        ExternalEndpointGuard.ValidatingDnsResolver resolver = guard.new ValidatingDnsResolver();
        // 显式放行（内网联调）时退化为系统解析
        assertThat(resolver.resolve("localhost")).isNotEmpty();
    }

    @Test
    void preflightRejectsCarrierGradeNatEndpoint() {
        assertThatThrownBy(() -> guard.validateEndpoint("http://100.64.0.1:8080/v1/a2a/agents/1"))
                .isInstanceOf(IllegalArgumentException.class)
                .hasMessageContaining("私有地址");
    }

    @Test
    void preflightRejectsIpv6UniqueLocalEndpoint() {
        assertThatThrownBy(() -> guard.validateEndpoint("http://[fd00::1]:8080/v1/a2a/agents/1"))
                .isInstanceOf(IllegalArgumentException.class)
                .hasMessageContaining("私有地址");
    }

    @Test
    void preflightRejectsNonHttpScheme() {
        assertThatThrownBy(() -> guard.validateEndpoint("file:///etc/passwd"))
                .isInstanceOf(IllegalArgumentException.class)
                .hasMessageContaining("http/https");
    }

    @Test
    void preflightRejectsMissingHost() {
        assertThatThrownBy(() -> guard.validateEndpoint("http:///v1/a2a"))
                .isInstanceOf(IllegalArgumentException.class)
                .hasMessageContaining("host");
    }

    @Test
    void preflightAllowsPublicHost() throws Exception {
        // 用公网 IP 字面量：preflight 需解析 host，IP 字面量不依赖 DNS
        assertThat(guard.validateEndpoint("https://8.8.8.8/v1/a2a/agents/1"))
                .isEqualTo("https://8.8.8.8/v1/a2a/agents/1");
    }

    private void setAllowPrivateHosts(boolean value) throws Exception {
        Field field = ExternalEndpointGuard.class.getDeclaredField("allowPrivateHosts");
        field.setAccessible(true);
        field.set(guard, value);
    }
}
