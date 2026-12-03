package io.lumina.agent.external;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.fasterxml.jackson.databind.node.TextNode;
import io.lumina.agent.security.ExternalEndpointGuard;
import io.lumina.common.core.ErrorCode;
import io.lumina.common.exception.BusinessException;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.apache.hc.client5.http.impl.classic.CloseableHttpClient;
import org.apache.hc.client5.http.protocol.HttpClientContext;
import org.apache.hc.client5.http.impl.classic.CloseableHttpResponse;
import org.apache.hc.client5.http.config.RequestConfig;
import org.apache.hc.core5.http.ContentType;
import org.apache.hc.core5.http.io.entity.EntityUtils;
import org.apache.hc.core5.http.io.entity.StringEntity;
import org.apache.hc.core5.http.io.support.ClassicRequestBuilder;
import org.apache.hc.core5.util.Timeout;
import org.springframework.stereotype.Component;

import java.util.Locale;
import java.util.Map;

/**
 * 通用 HTTP/JSON 外部 Agent 调用器
 *
 * <p>把任务文本填入请求体模板后发起 HTTP 调用，并从响应中按路径取出文本产出。
 *
 * <p><b>模板渲染的安全性</b>：请求体模板先被解析成 JSON 树，占位符替换发生在
 * <i>JSON 值节点</i>上（由 Jackson 负责转义），而不是字符串拼接后再 parse。
 * 后者会被任务文本里的引号破坏结构，甚至注入出额外的 JSON 字段。
 *
 * <p><b>取值路径</b>：JSONPath-lite——点号分隔的字段名 + 数字下标，
 * 如 {@code result.output}、{@code choices[0].message.content}。
 * 不支持通配/递归/过滤表达式（避免引入额外依赖与求值面）。
 *
 * @author Lumina Team
 * @since 3.15.0
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class HttpJsonExternalCaller {

    /** 请求体占位符：任务文本 */
    public static final String TASK_PLACEHOLDER = "{{task}}";

    /** 请求体占位符：会话 ID */
    public static final String CONVERSATION_PLACEHOLDER = "{{conversationId}}";

    /** GET 方法下承载任务文本的查询参数名 */
    private static final String GET_QUERY_PARAM = "q";

    /** 默认请求超时（毫秒） */
    private static final int DEFAULT_TIMEOUT_MS = 30000;

    /** 不得由固定头携带的凭据类请求头（凭据只走加密列） */
    private static final java.util.Set<String> CREDENTIAL_HEADERS = java.util.Set.of(
            "authorization", "proxy-authorization", "x-api-key");

    private final ExternalEndpointGuard endpointGuard;

    private final ObjectMapper objectMapper;

    /**
     * 调用外部 Agent
     *
     * @param config         外部 Agent 配置
     * @param task           任务文本
     * @param conversationId 会话 ID（可为 null）
     * @param apiKey         明文凭据（可为 null，由调用方现取现解密）
     * @return 调用结果
     */
    public ExternalAgentOutcome call(ExternalAgentConfig config, String task,
                                     String conversationId, String apiKey) {
        long start = System.currentTimeMillis();
        ExternalAgentOutcome outcome = new ExternalAgentOutcome();
        try {
            String endpoint = endpointGuard.validateEndpoint(config.getEndpoint());
            ClassicRequestBuilder builder = buildRequest(config, endpoint, task, conversationId);
            applyFixedHeaders(builder, config.getHeaders());
            applyAuth(builder, config.getAuthStyle(), apiKey);

            String body = execute(builder, resolveTimeoutMs(config));
            outcome.setHttpStatus(200);
            outcome.setText(extractText(objectMapper, body, config.getResponseTextPath()));
            outcome.setSuccess(true);
        } catch (BusinessException e) {
            outcome.setSuccess(false);
            outcome.setError(e.getMessage());
        } catch (Exception e) {
            log.warn("外部 HTTP 调用失败: agentId={}, endpoint={}, error={}",
                    config.getAgentId(), config.getEndpoint(), e.getMessage());
            outcome.setSuccess(false);
            outcome.setError(e.getMessage());
        }
        outcome.setDurationMs(System.currentTimeMillis() - start);
        return outcome;
    }

    // ==================== 私有方法 ====================

    private ClassicRequestBuilder buildRequest(ExternalAgentConfig config, String endpoint,
                                                String task, String conversationId) throws Exception {
        String method = config.getMethod() == null || config.getMethod().isBlank()
                ? "POST" : config.getMethod().trim().toUpperCase(Locale.ROOT);
        ClassicRequestBuilder builder = switch (method) {
            case "GET" -> ClassicRequestBuilder.get(endpoint)
                    .addParameter(GET_QUERY_PARAM, task == null ? "" : task);
            case "PUT" -> ClassicRequestBuilder.put(endpoint);
            case "DELETE" -> ClassicRequestBuilder.delete(endpoint);
            case "POST" -> ClassicRequestBuilder.post(endpoint);
            default -> throw new BusinessException(ErrorCode.EXTERNAL_AGENT_CONFIG_INVALID,
                    "不支持的 HTTP 方法: " + config.getMethod());
        };

        if ("GET".equals(method)) {
            return builder;
        }

        String template = config.getBodyTemplate();
        if (template == null || template.isBlank()) {
            return builder;
        }
        // 先解析成 JSON 树再渲染：任务文本永远进不了 JSON 结构
        JsonNode rendered = renderTemplate(objectMapper, template, task, conversationId);
        builder.setHeader("Content-Type", "application/json");
        builder.setEntity(new StringEntity(objectMapper.writeValueAsString(rendered),
                ContentType.APPLICATION_JSON));
        return builder;
    }

    /**
     * 渲染请求体模板
     *
     * <p>占位符替换发生在 <b>JSON 值节点</b>上：任务文本无论含引号、花括号还是
     * 换行，都只会被 Jackson 正确转义成字符串值，<b>不可能</b>改变 JSON 结构或
     * 注入出额外字段。
     *
     * @param mapper         ObjectMapper
     * @param templateJson   请求体模板（JSON 字符串）
     * @param task           任务文本
     * @param conversationId 会话 ID（可为 null）
     * @return 渲染后的 JSON 树
     */
    public static JsonNode renderTemplate(ObjectMapper mapper, String templateJson,
                                          String task, String conversationId) throws Exception {
        JsonNode parsed = mapper.readTree(templateJson);
        return render(mapper, parsed, task, conversationId);
    }

    /** 递归渲染 JSON 树中的文本叶子 */
    private static JsonNode render(ObjectMapper mapper, JsonNode node, String task, String conversationId) {
        if (node.isObject()) {
            ObjectNode result = mapper.createObjectNode();
            node.fields().forEachRemaining(entry ->
                    result.set(entry.getKey(), render(mapper, entry.getValue(), task, conversationId)));
            return result;
        }
        if (node.isArray()) {
            ArrayNode result = mapper.createArrayNode();
            node.forEach(item -> result.add(render(mapper, item, task, conversationId)));
            return result;
        }
        if (node.isTextual()) {
            return TextNode.valueOf(substitute(node.asText(), task, conversationId));
        }
        return node;
    }

    private static String substitute(String text, String task, String conversationId) {
        String result = text;
        if (result.contains(TASK_PLACEHOLDER)) {
            result = result.replace(TASK_PLACEHOLDER, task == null ? "" : task);
        }
        if (result.contains(CONVERSATION_PLACEHOLDER)) {
            result = result.replace(CONVERSATION_PLACEHOLDER, conversationId == null ? "" : conversationId);
        }
        return result;
    }

    /** 固定请求头；凭据类请求头一律忽略（凭据只走加密列，避免明文落配置） */
    private void applyFixedHeaders(ClassicRequestBuilder builder, Map<String, String> headers) {
        if (headers == null || headers.isEmpty()) {
            return;
        }
        headers.forEach((name, value) -> {
            if (name == null || name.isBlank() || value == null) {
                return;
            }
            if (CREDENTIAL_HEADERS.contains(name.trim().toLowerCase(Locale.ROOT))) {
                log.warn("忽略固定头中的凭据类请求头（凭据请使用加密存储字段）: {}", name);
                return;
            }
            builder.setHeader(name.trim(), value);
        });
    }

    private void applyAuth(ClassicRequestBuilder builder, String authStyle, String apiKey) {
        if (apiKey == null || apiKey.isBlank()) {
            return;
        }
        String style = (authStyle == null || authStyle.isBlank())
                ? ExternalAgentConfig.AUTH_BEARER : authStyle.trim();
        if (ExternalAgentConfig.AUTH_API_KEY_HEADER.equalsIgnoreCase(style)) {
            builder.setHeader("X-API-Key", apiKey.trim());
        } else if (!ExternalAgentConfig.AUTH_NONE.equalsIgnoreCase(style)) {
            builder.setHeader("Authorization", "Bearer " + apiKey.trim());
        }
    }

    private int resolveTimeoutMs(ExternalAgentConfig config) {
        Integer timeoutMs = config.getTimeoutMs();
        return timeoutMs == null || timeoutMs <= 0 ? DEFAULT_TIMEOUT_MS : timeoutMs;
    }

    /** 执行请求并断言 HTTP 2xx，返回响应体 */
    private String execute(ClassicRequestBuilder builder, int timeoutMs) throws Exception {
        RequestConfig requestConfig = RequestConfig.custom()
                .setConnectTimeout(Timeout.ofSeconds(10))
                .setResponseTimeout(Timeout.ofMilliseconds(timeoutMs))
                .build();
        CloseableHttpClient httpClient = endpointGuard.httpClient();
        HttpClientContext context = HttpClientContext.create();
        context.setRequestConfig(requestConfig);
        try (CloseableHttpResponse response = httpClient.execute(builder.build(), context)) {
            String body = response.getEntity() == null
                    ? "" : EntityUtils.toString(response.getEntity());
            int code = response.getCode();
            if (code >= 400) {
                throw new BusinessException(ErrorCode.EXTERNAL_AGENT_CALL_FAILED,
                        "外部 Agent 返回 HTTP " + code + ": " + truncate(body));
            }
            return body;
        }
    }

    /**
     * 从响应体中取出文本产出
     *
     * @param mapper           ObjectMapper
     * @param body             响应体
     * @param responseTextPath 取值路径（空 = 取整段 body）
     * @return 文本产出
     */
    public static String extractText(ObjectMapper mapper, String body, String responseTextPath) {
        if (responseTextPath == null || responseTextPath.isBlank()) {
            return body == null ? "" : body.trim();
        }
        JsonNode root;
        try {
            root = mapper.readTree(body == null ? "" : body);
        } catch (Exception e) {
            throw new BusinessException(ErrorCode.EXTERNAL_AGENT_CALL_FAILED,
                    "外部 Agent 响应不是合法 JSON: " + e.getMessage());
        }
        JsonNode value = resolvePath(root, responseTextPath);
        if (value == null || value.isMissingNode() || value.isNull()) {
            throw new BusinessException(ErrorCode.EXTERNAL_AGENT_CALL_FAILED,
                    "外部 Agent 响应中未找到取值路径: " + responseTextPath);
        }
        if (value.isTextual()) {
            return value.asText();
        }
        try {
            return mapper.writeValueAsString(value);
        } catch (Exception e) {
            throw new BusinessException(ErrorCode.EXTERNAL_AGENT_CALL_FAILED,
                    "外部 Agent 响应序列化失败: " + e.getMessage());
        }
    }

    /**
     * JSONPath-lite 解析：点号分隔字段名 + 数字下标
     *
     * @param root 响应 JSON 根
     * @param path 取值路径，如 result.output / choices[0].message.content
     * @return 命中的节点；未命中返回 null
     */
    public static JsonNode resolvePath(JsonNode root, String path) {
        JsonNode current = root;
        for (String segment : path.split("\\.")) {
            if (current == null || current.isMissingNode()) {
                return null;
            }
            String name = segment.trim();
            Integer index = null;
            int bracket = name.indexOf('[');
            if (bracket >= 0) {
                if (!name.endsWith("]")) {
                    throw new BusinessException(ErrorCode.EXTERNAL_AGENT_CONFIG_INVALID,
                            "取值路径格式非法: " + path);
                }
                String rawIndex = name.substring(bracket + 1, name.length() - 1).trim();
                try {
                    index = Integer.parseInt(rawIndex);
                } catch (NumberFormatException e) {
                    throw new BusinessException(ErrorCode.EXTERNAL_AGENT_CONFIG_INVALID,
                            "取值路径下标非法: " + path);
                }
                name = name.substring(0, bracket).trim();
            }
            if (!name.isEmpty()) {
                if (!current.isObject()) {
                    return null;
                }
                current = current.get(name);
            }
            if (index != null) {
                if (current == null || !current.isArray() || index < 0 || index >= current.size()) {
                    return null;
                }
                current = current.get(index);
            }
        }
        return current;
    }

    private static String truncate(String text) {
        if (text == null) {
            return "";
        }
        return text.length() <= 300 ? text : text.substring(0, 300) + "...";
    }
}
