package io.lumina.agent.external;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import io.lumina.agent.security.ExternalEndpointGuard;
import lombok.RequiredArgsConstructor;
import org.apache.hc.client5.http.impl.classic.CloseableHttpClient;
import org.apache.hc.client5.http.impl.classic.CloseableHttpResponse;
import org.apache.hc.core5.http.ClassicHttpRequest;
import org.apache.hc.core5.http.ContentType;
import org.apache.hc.core5.http.io.entity.EntityUtils;
import org.apache.hc.core5.http.io.entity.StringEntity;
import org.apache.hc.core5.http.io.support.ClassicRequestBuilder;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

/**
 * A2A（Agent2Agent）协议客户端
 *
 * <p>把 A2A 的 JSON-RPC 交互抽成独立库，供两处复用：
 * <ul>
 *   <li>{@link io.lumina.agent.tool.A2aClientToolProvider}——暴露为 LLM 工具，
 *       供模型临场委派（入参为裸 URL + 明文 apiKey）；</li>
 *   <li>{@link ExternalAgentExecutor}——纳管为外部 Agent 后按注册配置调用
 *       （端点与凭据来自数据库，不经模型）。</li>
 * </ul>
 *
 * <p>本类是库而非工具：**抛异常而不返回 "Error: ..." 字符串**，由调用方按各自
 * 的呈现要求包装。出站安全由 {@link ExternalEndpointGuard} 统一兜底
 * （请求前快速校验 + 连接时 DNS 解析校验）。
 *
 * @author Lumina Team
 * @since 3.15.0
 */
@Component
@RequiredArgsConstructor
public class A2aClient {

    private final ExternalEndpointGuard endpointGuard;

    private final ObjectMapper objectMapper;

    /**
     * 探测远端 Agent Card（发现：确认对方能力后再委派）
     *
     * <p>卡片从 {@code {endpoint 父路径}/card} 获取。返回值是远端可控内容，
     * 调用方需自行决定是否做出口安检。
     *
     * @param url 对方 Agent 的 JSON-RPC 端点
     * @return 卡片原始 JSON
     */
    public JsonNode fetchAgentCard(String url) throws Exception {
        String endpoint = endpointGuard.validateEndpoint(url);
        String cardUrl = endpoint.replaceAll("/+$", "") + "/../card";
        String body = executeForBody(ClassicRequestBuilder.get(cardUrl).build(), null);
        return objectMapper.readTree(body);
    }

    /**
     * 委派任务并等待终态（message/send 提交 + tasks/get 轮询）
     *
     * @param endpoint            对方 Agent 的 JSON-RPC 端点
     * @param message             要委派的任务文本
     * @param apiKey              可选 Bearer 凭据
     * @param pollIntervalMs      轮询间隔（毫秒）
     * @param pollTimeoutSeconds  轮询总超时（秒）
     * @return 终态任务的文本产出
     * @throws A2aClientException 远端未返回任务 ID / 轮询超时 / 任务未完成
     */
    public String sendMessageAndWait(String endpoint, String message, String apiKey,
                                     long pollIntervalMs, long pollTimeoutSeconds) throws Exception {
        String validated = endpointGuard.validateEndpoint(endpoint);

        // 1) message/send 提交任务
        ObjectNode sendBody = rpcBody("message/send");
        ObjectNode a2aMessage = sendBody.putObject("params").putObject("message");
        a2aMessage.put("role", "user");
        a2aMessage.put("messageId", UUID.randomUUID().toString());
        a2aMessage.putArray("parts").addObject().put("type", "text").put("text", message);
        JsonNode sendResult = executeRpc(validated, apiKey, sendBody);
        JsonNode task = sendResult.path("result");
        String taskId = task.path("id").asText("");
        String state = task.path("status").path("state").asText("");
        if (taskId.isEmpty()) {
            throw new A2aClientException("对方未返回任务 ID: " + compact(sendResult));
        }

        // 2) 已终态直接返回，否则轮询 tasks/get
        long deadline = System.currentTimeMillis() + pollTimeoutSeconds * 1000;
        while (!isTerminal(state)) {
            if (System.currentTimeMillis() >= deadline) {
                throw new A2aClientException("等待远端 Agent 超时（" + pollTimeoutSeconds
                        + "s），任务 ID: " + taskId + "，可稍后用 tasks/get 查询");
            }
            Thread.sleep(pollIntervalMs);
            ObjectNode getBody = rpcBody("tasks/get");
            getBody.putObject("params").put("id", taskId);
            task = executeRpc(validated, apiKey, getBody).path("result");
            state = task.path("status").path("state").asText("");
        }

        if ("completed".equals(state)) {
            return extractText(task);
        }
        String failureMessage = task.path("status").path("message").asText("");
        throw new A2aClientException("远端任务未完成（state=" + state
                + (failureMessage.isEmpty() ? "" : ", message=" + failureMessage) + "）");
    }

    // ==================== 私有方法 ====================

    private JsonNode executeRpc(String endpoint, String apiKey, ObjectNode body) throws Exception {
        ClassicRequestBuilder builder = ClassicRequestBuilder.post(endpoint)
                .setHeader("Content-Type", "application/json")
                .setEntity(new StringEntity(objectMapper.writeValueAsString(body),
                        ContentType.APPLICATION_JSON));
        String responseBody = executeForBody(builder.build(), apiKey);
        JsonNode json = objectMapper.readTree(responseBody);
        JsonNode error = json.path("error");
        if (!error.isMissingNode() && !error.isNull()) {
            throw new IllegalStateException("JSON-RPC 错误 " + error.path("code").asInt()
                    + ": " + error.path("message").asText());
        }
        return json;
    }

    /** 执行请求并断言 HTTP 2xx，返回响应体 */
    private String executeForBody(ClassicHttpRequest request, String apiKey) throws Exception {
        if (apiKey != null && !apiKey.isBlank()) {
            request.setHeader("Authorization", "Bearer " + apiKey.trim());
        }
        CloseableHttpClient httpClient = endpointGuard.httpClient();
        try (CloseableHttpResponse response = httpClient.execute(request)) {
            String body = response.getEntity() == null
                    ? "" : EntityUtils.toString(response.getEntity());
            int code = response.getCode();
            if (code >= 400) {
                throw new IllegalStateException("HTTP " + code + (body.isEmpty() ? ""
                        : ": " + compact(objectMapper.readTree(body))));
            }
            return body;
        }
    }

    private static boolean isTerminal(String state) {
        return "completed".equals(state) || "failed".equals(state)
                || "canceled".equals(state) || "rejected".equals(state);
    }

    /** completed 任务：拼接全部文本 Artifact */
    private static String extractText(JsonNode task) {
        List<String> texts = new ArrayList<>();
        for (JsonNode artifact : task.path("artifacts")) {
            for (JsonNode part : artifact.path("parts")) {
                String text = part.path("text").asText("");
                if (!text.isEmpty()) {
                    texts.add(text);
                }
            }
        }
        return texts.isEmpty() ? "(远端任务完成，但未返回文本产出)" : String.join("\n\n", texts);
    }

    private ObjectNode rpcBody(String method) {
        ObjectNode body = objectMapper.createObjectNode();
        body.put("jsonrpc", "2.0");
        body.put("id", UUID.randomUUID().toString());
        body.put("method", method);
        return body;
    }

    private static String compact(JsonNode node) {
        String text = node.toString();
        return text.length() <= 300 ? text : text.substring(0, 300) + "...";
    }
}
