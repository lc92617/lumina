package io.lumina.agent.external;

/**
 * 外部 Agent 凭据供给（业务层实现）
 *
 * <p>{@code lumina-agent-core} 不依赖 {@code lumina-business-agent}，读不到
 * {@code lumina_agent} 表，因此凭据的读取与解密必须由业务层提供。本接口是
 * 框架层与业务层之间唯一的凭据通道。
 *
 * <p>实现约定：**现取现解密、用完即弃**——返回的明文不得进入
 * {@code AgentConfig}、缓存、日志或 Trace。
 *
 * @author Lumina Team
 * @since 3.15.0
 */
public interface ExternalCredentialProvider {

    /**
     * 解析指定 Agent 的访问凭据
     *
     * @param agentId 本方 Agent ID
     * @return 明文凭据；未配置时返回 null
     */
    String resolveApiKey(Long agentId);
}
