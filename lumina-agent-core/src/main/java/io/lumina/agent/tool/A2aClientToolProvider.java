package io.lumina.agent.tool;

import com.fasterxml.jackson.databind.JsonNode;
import io.lumina.agent.external.A2aClient;
import io.lumina.agent.external.A2aClientException;
import io.lumina.agent.security.ExternalContentSanitizer;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

/**
 * A2A（Agent2Agent）客户端工具提供者
 *
 * <p>让 Lumina Agent 以 A2A 开放协议调用外部远端 Agent：发现（getAgentCard）
 * 与委派（callAgent = message/send + tasks/get 轮询直到终态）。
 *
 * <p>本类只做"工具层包装"：协议交互在 {@link A2aClient}，出站安全在
 * {@link io.lumina.agent.security.ExternalEndpointGuard}（请求前快速校验 +
 * 连接时 DNS 解析校验，双层防线，详见 ADR-001）。
 *
 * <p>出口安检：外部 Agent 的返回文本（与 Agent Card 内容）进入本方模型上下文
 * 前经 {@link ExternalContentSanitizer} 安检（可选装配，未注册实现时放行）——
 * 外部产出 = 外部可控的提示注入源。
 *
 * @author Lumina Team
 * @since 3.12.0
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class A2aClientToolProvider {

    private final A2aClient a2aClient;

    @Value("${lumina.agent.a2a.poll-interval-ms:2000}")
    private long pollIntervalMs;

    @Value("${lumina.agent.a2a.poll-timeout-seconds:120}")
    private long pollTimeoutSeconds;

    /** 外部内容安检（业务层可选装配，缺失时放行——与 Sink 扩展模式一致） */
    @Autowired(required = false)
    private ExternalContentSanitizer contentSanitizer;

    /**
     * 获取远端 A2A Agent Card（发现：确认对方能力后再委派）
     */
    @AgentTool(
        name = "a2a.getAgentCard",
        description = "获取远端 A2A Agent 的能力卡片（名称、描述、技能声明），用于在委派任务前确认对方能力。参数 url 为对方 Agent 的 JSON-RPC 端点地址（卡片从 {url}/../card 获取）。",
        category = "a2a"
    )
    public String getAgentCard(String url) {
        try {
            return executeCard(url);
        } catch (Exception e) {
            return "Error: 获取 Agent Card 失败: " + e.getMessage();
        }
    }

    /**
     * 调用远端 A2A Agent（message/send 提交 + tasks/get 轮询直到终态）
     *
     * @param agentUrl 远端 Agent 的 JSON-RPC 端点（Agent Card 的 url 字段）
     * @param message  要委派的任务文本
     * @param apiKey   可选的 Bearer 凭据（远端要求认证时使用）
     */
    @AgentTool(
        name = "a2a.callAgent",
        description = "通过 A2A 协议把任务委派给远端 Agent 并等待结果。参数：agentUrl（对方 Agent Card 中的 url，JSON-RPC 端点）、message（任务文本）、apiKey（可选，对方要求 Bearer 认证时提供）。",
        category = "a2a"
    )
    public String callAgent(String agentUrl, String message, String apiKey) {
        if (agentUrl == null || agentUrl.isBlank() || message == null || message.isBlank()) {
            return "Error: agentUrl 与 message 不能为空";
        }
        try {
            String text = a2aClient.sendMessageAndWait(agentUrl, message, apiKey,
                    pollIntervalMs, pollTimeoutSeconds);
            return screened(text, agentUrl);
        } catch (A2aClientException e) {
            return "Error: " + e.getMessage();
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return "Error: 调用被中断";
        } catch (Exception e) {
            log.warn("A2A 调用失败: url={}, error={}", agentUrl, e.getMessage());
            return "Error: A2A 调用失败: " + e.getMessage();
        }
    }

    // ==================== 私有方法 ====================

    /** 探测 Agent Card：优先 {endpoint 父路径}/card（内容同样过出口安检） */
    private String executeCard(String url) throws Exception {
        JsonNode card = a2aClient.fetchAgentCard(url);
        StringBuilder sb = new StringBuilder();
        sb.append("name: ").append(card.path("name").asText()).append('\n');
        sb.append("description: ").append(card.path("description").asText()).append('\n');
        sb.append("url: ").append(card.path("url").asText()).append('\n');
        for (JsonNode skill : card.path("skills")) {
            sb.append("skill: ").append(skill.path("name").asText())
                    .append(" - ").append(skill.path("description").asText()).append('\n');
        }
        return screened(sb.toString(), url);
    }

    /** 出口安检：外部内容进入本方模型上下文前的统一收口 */
    private String screened(String content, String sourceUrl) {
        if (contentSanitizer == null) {
            return content;
        }
        return contentSanitizer.sanitize(content, "a2a:" + sourceUrl);
    }
}
