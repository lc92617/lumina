package io.lumina.agent.external;

import io.lumina.agent.security.ExternalContentSanitizer;
import io.lumina.common.core.ErrorCode;
import io.lumina.common.exception.BusinessException;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

/**
 * 外部 Agent 执行器
 *
 * <p>按注册的协议分派调用（A2A / 通用 HTTP/JSON），统一收口出站安检与嵌套防护。
 *
 * <p><b>凭据</b>：由业务层实现的 {@link ExternalCredentialProvider} 现取现解密，
 * 用完即弃——明文不进 {@code AgentConfig}、不进缓存、不进日志。
 *
 * <p><b>出口安检</b>：远端产出 = 外部可控的提示注入源，进入本方上下文 / 落库 /
 * 作为工作流下游输入之前，统一经 {@link ExternalContentSanitizer} 安检
 * （可选装配，未注册实现时放行——与 Sink 扩展模式一致）。
 *
 * @author Lumina Team
 * @since 3.15.0
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class ExternalAgentExecutor {

    /** 同线程嵌套调用上限（防止同栈内自我调用） */
    private static final int MAX_CALL_DEPTH = 1;

    /** A2A 轮询间隔默认值（毫秒） */
    private static final long DEFAULT_POLL_INTERVAL_MS = 2000L;

    /** A2A 轮询总超时默认值（秒） */
    private static final long DEFAULT_POLL_TIMEOUT_SECONDS = 60L;

    /** A2A 轮询总超时上限（秒）——外部调用是同步阻塞的，必须封顶 */
    private static final long MAX_POLL_TIMEOUT_SECONDS = 60L;

    private final A2aClient a2aClient;

    private final HttpJsonExternalCaller httpJsonCaller;

    /** 业务层提供的凭据供给（可选：未装配时按无凭据调用） */
    @Autowired(required = false)
    private ExternalCredentialProvider credentialProvider;

    /** 外部内容安检（可选装配，缺失时放行） */
    @Autowired(required = false)
    private ExternalContentSanitizer contentSanitizer;

    /** 同线程嵌套调用深度 */
    private static final ThreadLocal<Integer> CALL_DEPTH = ThreadLocal.withInitial(() -> 0);

    /**
     * 调用外部 Agent
     *
     * @param config         外部 Agent 配置
     * @param task           任务文本
     * @param conversationId 会话 ID（可为 null）
     * @return 调用结果（失败以 outcome.error 呈现，不抛异常）
     */
    public ExternalAgentOutcome execute(ExternalAgentConfig config, String task, String conversationId) {
        if (CALL_DEPTH.get() >= MAX_CALL_DEPTH) {
            throw new BusinessException(ErrorCode.EXTERNAL_AGENT_DEPTH_EXCEEDED,
                    "外部 Agent 嵌套调用超过上限（" + MAX_CALL_DEPTH + "），已拒绝");
        }
        CALL_DEPTH.set(CALL_DEPTH.get() + 1);
        try {
            String apiKey = resolveApiKey(config.getAgentId());
            ExternalAgentOutcome outcome = dispatch(config, task, conversationId, apiKey);
            if (outcome.isSuccess() && outcome.getText() != null && contentSanitizer != null) {
                String screened = contentSanitizer.sanitize(outcome.getText(), sourceLabel(config));
                // 安检实现返回 null 时保留原值：可选扩展不应把远端产出抹掉
                if (screened != null) {
                    outcome.setText(screened);
                }
            }
            return outcome;
        } finally {
            CALL_DEPTH.set(Math.max(0, CALL_DEPTH.get() - 1));
        }
    }

    // ==================== 私有方法 ====================

    private ExternalAgentOutcome dispatch(ExternalAgentConfig config, String task,
                                          String conversationId, String apiKey) {
        String protocol = config.getProtocol();
        if (protocol == null || protocol.isBlank()) {
            throw new BusinessException(ErrorCode.EXTERNAL_AGENT_CONFIG_INVALID, "外部 Agent 未配置协议");
        }
        if (ExternalAgentConfig.PROTOCOL_A2A.equalsIgnoreCase(protocol)) {
            return callA2a(config, task, apiKey);
        }
        if (ExternalAgentConfig.PROTOCOL_HTTP_JSON.equalsIgnoreCase(protocol)) {
            return httpJsonCaller.call(config, task, conversationId, apiKey);
        }
        throw new BusinessException(ErrorCode.EXTERNAL_AGENT_CONFIG_INVALID, "不支持的外部协议: " + protocol);
    }

    private ExternalAgentOutcome callA2a(ExternalAgentConfig config, String task, String apiKey) {
        long start = System.currentTimeMillis();
        ExternalAgentOutcome outcome = new ExternalAgentOutcome();
        try {
            String text = a2aClient.sendMessageAndWait(config.getEndpoint(), task, apiKey,
                    pollIntervalMs(config), pollTimeoutSeconds(config));
            outcome.setSuccess(true);
            outcome.setText(text);
        } catch (Exception e) {
            log.warn("外部 A2A 调用失败: agentId={}, endpoint={}, error={}",
                    config.getAgentId(), config.getEndpoint(), e.getMessage());
            outcome.setSuccess(false);
            outcome.setError(e.getMessage());
        }
        outcome.setDurationMs(System.currentTimeMillis() - start);
        return outcome;
    }

    private long pollIntervalMs(ExternalAgentConfig config) {
        Long value = config.getPollIntervalMs();
        return value == null || value <= 0 ? DEFAULT_POLL_INTERVAL_MS : value;
    }

    /** 轮询总超时：取配置值并封顶（外部调用同步阻塞线程，必须有上限） */
    private long pollTimeoutSeconds(ExternalAgentConfig config) {
        Long value = config.getPollTimeoutSeconds();
        long seconds = value == null || value <= 0 ? DEFAULT_POLL_TIMEOUT_SECONDS : value;
        return Math.min(seconds, MAX_POLL_TIMEOUT_SECONDS);
    }

    /** 现取现解密：明文只在本次调用的栈内存活 */
    private String resolveApiKey(Long agentId) {
        if (credentialProvider == null || agentId == null) {
            return null;
        }
        return credentialProvider.resolveApiKey(agentId);
    }

    private String sourceLabel(ExternalAgentConfig config) {
        return config.getProtocol() + ":" + config.getEndpoint();
    }
}
