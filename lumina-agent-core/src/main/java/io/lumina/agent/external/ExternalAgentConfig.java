package io.lumina.agent.external;

import lombok.Data;

import java.io.Serializable;
import java.util.Map;

/**
 * 外部 Agent 配置
 *
 * <p>描述"如何调用一个运行在本系统之外的 Agent"，序列化后存于
 * {@code lumina_agent.external_config}。
 *
 * <p><b>不含凭据</b>——访问凭据独立加密存储，由
 * {@link ExternalCredentialProvider} 按 agentId 现取现解密。这样配置对象
 * 可以安全地进入 {@code AgentConfig}、日志与缓存。
 *
 * @author Lumina Team
 * @since 3.15.0
 */
@Data
public class ExternalAgentConfig implements Serializable {

    private static final long serialVersionUID = 1L;

    /** 外部 Agent 的 agentType 取值（唯一定义处：领域枚举与引擎层共用） */
    public static final String AGENT_TYPE = "External";

    /** 协议：A2A（JSON-RPC 委派） */
    public static final String PROTOCOL_A2A = "A2A";

    /** 协议：通用 HTTP/JSON */
    public static final String PROTOCOL_HTTP_JSON = "HTTP_JSON";

    /** 由 Pi 发起轮次，Lumina 提供共享服务。 */
    public static final String PROTOCOL_PI_RUNTIME = "PI_RUNTIME";

    /** 认证方式：Authorization: Bearer {key} */
    public static final String AUTH_BEARER = "BEARER";

    /** 认证方式：X-API-Key: {key} */
    public static final String AUTH_API_KEY_HEADER = "API_KEY_HEADER";

    /** 认证方式：不带凭据 */
    public static final String AUTH_NONE = "NONE";

    /** 本方 Agent ID（由服务端回填，用于定位凭据） */
    private Long agentId;

    /** 本方 Agent 名称（用于日志与 Trace） */
    private String agentName;

    /** 协议（{@link #PROTOCOL_A2A} / {@link #PROTOCOL_HTTP_JSON}） */
    private String protocol;

    private Long runtimeProviderId;
    private String runtimePromptName;

    /** 目标端点 */
    private String endpoint;

    /** HTTP 方法（HTTP_JSON 协议，默认 POST） */
    private String method;

    /** 固定请求头（不含凭据，凭据按 authStyle 单独注入） */
    private Map<String, String> headers;

    /** 认证方式（{@link #AUTH_BEARER} / {@link #AUTH_API_KEY_HEADER} / {@link #AUTH_NONE}） */
    private String authStyle;

    /** 请求体模板（HTTP_JSON 协议），支持 {{task}} / {{conversationId}} 占位符 */
    private String bodyTemplate;

    /** 响应取值路径（HTTP_JSON 协议），点号 + 数字下标，如 result.output / choices[0].message.content */
    private String responseTextPath;

    /** 单次请求超时（毫秒） */
    private Integer timeoutMs;

    /** 轮询间隔（毫秒，A2A 协议） */
    private Long pollIntervalMs;

    /** 轮询总超时（秒，A2A 协议） */
    private Long pollTimeoutSeconds;

    /** 发现到的远端 Agent Card（"发现"动作写入，服务端管理） */
    private ExternalAgentCard discoveredCard;
}
