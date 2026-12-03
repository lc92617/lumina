package io.lumina.agent.security;

import io.lumina.agent.util.InetAddresses;
import lombok.extern.slf4j.Slf4j;
import org.apache.hc.client5.http.DnsResolver;
import org.apache.hc.client5.http.SystemDefaultDnsResolver;
import org.apache.hc.client5.http.impl.classic.CloseableHttpClient;
import org.apache.hc.client5.http.impl.classic.HttpClientBuilder;
import org.apache.hc.client5.http.config.RequestConfig;
import org.apache.hc.core5.util.Timeout;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import java.net.InetAddress;
import java.net.URI;
import java.net.UnknownHostException;
import java.time.Duration;

/**
 * 外部端点出站防护（SSRF 双层防线 + 加固 HTTP 客户端）
 *
 * <p>所有指向外部系统的出站调用（A2A 客户端、通用 HTTP/JSON 外部 Agent 调用）
 * 共用本组件，保证 SSRF 判定逻辑只有一份实现：
 * <ul>
 *   <li>请求前快速校验 {@link #validateEndpoint(String)}：scheme/host 合法性 +
 *       私网地址判定（fail-fast，给出可读错误）；</li>
 *   <li>连接时权威校验 {@link ValidatingDnsResolver}：Apache HttpClient 建连
 *       时经自定义 DnsResolver 解析，解析出的每个地址都过同一份私网判定，
 *       未通过即拒连——校验与连接使用同一次解析，从构造上消除"校验后、
 *       连接前再次解析"的 TOCTOU / DNS rebinding 缝隙。重定向默认不跟随。</li>
 * </ul>
 * 可经 {@code lumina.agent.a2a.allow-private-hosts=true} 放行（仅建议内网
 * 部署使用，同时作用于两层校验）。
 *
 * @author Lumina Team
 * @since 3.15.0
 */
@Slf4j
@Component
public class ExternalEndpointGuard {

    /** 单次 HTTP 请求默认超时 */
    private static final Duration REQUEST_TIMEOUT = Duration.ofSeconds(30);

    @Value("${lumina.agent.a2a.allow-private-hosts:false}")
    private boolean allowPrivateHosts;

    /** 连接时校验的传输客户端（校验逻辑见 {@link ValidatingDnsResolver}） */
    private final CloseableHttpClient httpClient = buildHttpClient();

    private CloseableHttpClient buildHttpClient() {
        // DnsResolver 挂在连接管理器上：classic HttpClientBuilder 无此入口，
        // 连接时解析 → ValidatingDnsResolver 校验 → 校验与连接同一次解析
        org.apache.hc.client5.http.impl.io.PoolingHttpClientConnectionManager connectionManager =
                org.apache.hc.client5.http.impl.io.PoolingHttpClientConnectionManagerBuilder.create()
                        .setDnsResolver(new ValidatingDnsResolver())
                        .build();
        return HttpClientBuilder.create()
                .setConnectionManager(connectionManager)
                .disableRedirectHandling()
                .setDefaultRequestConfig(RequestConfig.custom()
                        .setConnectTimeout(Timeout.ofSeconds(10))
                        .setResponseTimeout(Timeout.ofSeconds(REQUEST_TIMEOUT.toSeconds()))
                        .build())
                .build();
    }

    /**
     * 请求前快速校验：仅 http/https，默认拒绝私网/环回目标（fail-fast）
     *
     * <p>连接时的权威校验在 {@link ValidatingDnsResolver}——两层共用
     * {@link InetAddresses#isPrivateOrLocal(InetAddress)} 谓词。
     *
     * @param url 目标端点
     * @return 规范化后的端点 URL
     * @throws Exception scheme 非法、缺 host 或目标为主机私有地址
     */
    public String validateEndpoint(String url) throws Exception {
        URI uri = URI.create(url.trim());
        String scheme = uri.getScheme() == null ? "" : uri.getScheme().toLowerCase();
        if (!scheme.equals("http") && !scheme.equals("https")) {
            throw new IllegalArgumentException("仅支持 http/https 端点");
        }
        if (uri.getHost() == null) {
            throw new IllegalArgumentException("端点缺少 host");
        }
        if (!allowPrivateHosts) {
            for (InetAddress address : InetAddress.getAllByName(uri.getHost())) {
                if (InetAddresses.isPrivateOrLocal(address)) {
                    throw new IllegalArgumentException(
                            "目标为主机私有地址，默认禁止（内网联调可配置 lumina.agent.a2a.allow-private-hosts=true）: "
                            + uri.getHost());
                }
            }
        }
        return uri.toString();
    }

    /**
     * 获取加固的 HTTP 客户端（连接时校验 + 不跟随重定向）
     */
    public CloseableHttpClient httpClient() {
        return httpClient;
    }

    /**
     * 连接时校验的 DNS 解析器（SSRF 权威防线）
     *
     * <p>Apache HttpClient 建连时调用本解析器：先做系统解析，再对每个地址
     * 过 {@link InetAddresses#isPrivateOrLocal(InetAddress)} 判定，未通过即
     * 抛 {@link UnknownHostException} 拒绝建连。校验与连接使用同一次解析，
     * DNS rebinding（校验时返回公网 IP、连接时返回私网 IP）无法绕过。
     * 允许私网（allow-private-hosts=true）时退化为系统解析。
     */
    class ValidatingDnsResolver implements DnsResolver {

        @Override
        public InetAddress[] resolve(String host) throws UnknownHostException {
            InetAddress[] addresses = SystemDefaultDnsResolver.INSTANCE.resolve(host);
            if (allowPrivateHosts) {
                return addresses;
            }
            for (InetAddress address : addresses) {
                if (InetAddresses.isPrivateOrLocal(address)) {
                    log.warn("SSRF 防护：连接时解析到私有地址，拒绝建连: host={}, addr={}",
                            host, address.getHostAddress());
                    throw new UnknownHostException(
                            "目标解析到私有地址，已拒绝连接（SSRF 防护）: " + host);
                }
            }
            return addresses;
        }

        @Override
        public String resolveCanonicalHostname(String host) throws UnknownHostException {
            return SystemDefaultDnsResolver.INSTANCE.resolveCanonicalHostname(host);
        }
    }
}
