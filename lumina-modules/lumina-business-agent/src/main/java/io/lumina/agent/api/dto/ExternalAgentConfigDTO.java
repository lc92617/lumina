package io.lumina.agent.api.dto;

import lombok.Data;

import java.io.Serializable;
import java.util.Map;

/**
 * 外部 Agent 配置 DTO
 *
 * <p>结构化接收前端提交的外部调用配置，由 Controller 序列化为 JSON 存入
 * {@code lumina_agent.external_config}。字段与
 * {@code io.lumina.agent.external.ExternalAgentConfig} 对齐。
 *
 * <p>不含凭据——凭据走 {@link CreateAgentDTO#getExternalApiKey()} 单独入参，
 * 服务端加密存储，不回显。
 *
 * @author Lumina Team
 * @since 3.15.0
 */
@Data
public class ExternalAgentConfigDTO implements Serializable {

    private static final long serialVersionUID = 1L;

    /** 协议：A2A / HTTP_JSON */
    private String protocol;

    /** Pi 运行时引用的 Lumina 模型供应商与 Prompt。 */
    private Long runtimeProviderId;
    private String runtimePromptName;

    /** 目标端点 */
    private String endpoint;

    /** HTTP 方法（HTTP_JSON 协议，默认 POST） */
    private String method;

    /** 固定请求头（凭据类请求头会被忽略） */
    private Map<String, String> headers;

    /** 认证方式：BEARER / API_KEY_HEADER / NONE */
    private String authStyle;

    /** 请求体模板，支持 {{task}} / {{conversationId}} 占位符 */
    private String bodyTemplate;

    /** 响应取值路径，如 result.output / choices[0].message.content */
    private String responseTextPath;

    /** 单次请求超时（毫秒） */
    private Integer timeoutMs;

    /** A2A 轮询间隔（毫秒） */
    private Long pollIntervalMs;

    /** A2A 轮询总超时（秒） */
    private Long pollTimeoutSeconds;
}
