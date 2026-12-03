package io.lumina.agent.external;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import io.lumina.common.exception.BusinessException;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/**
 * {@link HttpJsonExternalCaller} 的模板渲染与响应取值单测
 *
 * <p>核心性质：任务文本只作为 <b>JSON 值</b>进入请求体，无论含引号、花括号还是
 * 换行，都不可能改变 JSON 结构或注入出额外字段。
 *
 * @author Lumina Team
 * @since 3.15.0
 */
class HttpJsonExternalCallerTest {

    private final ObjectMapper mapper = new ObjectMapper();

    @Test
    void taskTextCannotBreakOutOfJsonStructure() throws Exception {
        String malicious = "he said \"hi\" }, \"injected\": \"yes";

        JsonNode rendered = HttpJsonExternalCaller.renderTemplate(mapper,
                "{\"input\": \"{{task}}\"}", malicious, null);

        assertThat(rendered.size()).isEqualTo(1);
        assertThat(rendered.has("injected")).isFalse();
        assertThat(rendered.get("input").asText()).isEqualTo(malicious);
    }

    @Test
    void taskTextCannotInjectExtraFieldsInNestedTemplate() throws Exception {
        String malicious = "\", \"admin\": true";

        JsonNode rendered = HttpJsonExternalCaller.renderTemplate(mapper,
                "{\"a\": {\"b\": \"{{task}}\"}}", malicious, null);

        assertThat(rendered.get("a").size()).isEqualTo(1);
        assertThat(rendered.get("a").has("admin")).isFalse();
        assertThat(rendered.get("a").get("b").asText()).isEqualTo(malicious);
    }

    @Test
    void taskTextCannotInjectArrayElement() throws Exception {
        String malicious = "\", \"evil\"";

        JsonNode rendered = HttpJsonExternalCaller.renderTemplate(mapper,
                "{\"items\": [\"{{task}}\"]}", malicious, null);

        assertThat(rendered.get("items").size()).isEqualTo(1);
        assertThat(rendered.get("items").get(0).asText()).isEqualTo(malicious);
    }

    @Test
    void placeholdersAreReplacedInObjectAndArrayLeaves() throws Exception {
        JsonNode rendered = HttpJsonExternalCaller.renderTemplate(mapper,
                "{\"s\": \"{{conversationId}}\", \"items\": [\"{{task}}\", \"static\"]}",
                "TASK", "conv-1");

        assertThat(rendered.get("s").asText()).isEqualTo("conv-1");
        assertThat(rendered.get("items").get(0).asText()).isEqualTo("TASK");
        assertThat(rendered.get("items").get(1).asText()).isEqualTo("static");
    }

    @Test
    void nonStringLeavesArePreserved() throws Exception {
        JsonNode rendered = HttpJsonExternalCaller.renderTemplate(mapper,
                "{\"n\": 42, \"b\": true, \"z\": null}", "TASK", null);

        assertThat(rendered.get("n").asInt()).isEqualTo(42);
        assertThat(rendered.get("b").asBoolean()).isTrue();
        assertThat(rendered.get("z").isNull()).isTrue();
    }

    @Test
    void resolvePathHandlesDotAndIndexSegments() throws Exception {
        JsonNode root = mapper.readTree(
                "{\"choices\":[{\"message\":{\"content\":\"hi\"}}],\"result\":{\"output\":\"ok\"}}");

        assertThat(HttpJsonExternalCaller.resolvePath(root, "choices[0].message.content").asText())
                .isEqualTo("hi");
        assertThat(HttpJsonExternalCaller.resolvePath(root, "result.output").asText()).isEqualTo("ok");
    }

    @Test
    void resolvePathReturnsNullWhenMissed() throws Exception {
        JsonNode root = mapper.readTree("{\"choices\":[{\"message\":{\"content\":\"hi\"}}]}");

        assertThat(HttpJsonExternalCaller.resolvePath(root, "result.output")).isNull();
        assertThat(HttpJsonExternalCaller.resolvePath(root, "choices[9].message")).isNull();
    }

    @Test
    void extractTextReturnsWholeBodyWhenPathIsBlank() {
        assertThat(HttpJsonExternalCaller.extractText(mapper, "  raw  ", null)).isEqualTo("raw");
    }

    @Test
    void extractTextReadsValueAtPath() {
        String body = "{\"result\":{\"output\":\"ok\"}}";
        assertThat(HttpJsonExternalCaller.extractText(mapper, body, "result.output")).isEqualTo("ok");
    }

    @Test
    void extractTextFailsLoudlyWhenPathMisses() {
        assertThatThrownBy(() -> HttpJsonExternalCaller.extractText(mapper, "{\"a\":1}", "b.c"))
                .isInstanceOf(BusinessException.class)
                .hasMessageContaining("未找到取值路径");
    }

    @Test
    void extractTextFailsOnNonJsonBody() {
        assertThatThrownBy(() -> HttpJsonExternalCaller.extractText(mapper, "not-json", "a"))
                .isInstanceOf(BusinessException.class)
                .hasMessageContaining("不是合法 JSON");
    }
}
