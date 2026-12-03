package io.lumina.agent.external;

import io.lumina.agent.security.ExternalContentSanitizer;
import io.lumina.common.exception.BusinessException;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.Mockito;
import org.springframework.test.util.ReflectionTestUtils;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

/**
 * {@link ExternalAgentExecutor} 协议分派、凭据注入、出口安检与嵌套防护单测
 *
 * @author Lumina Team
 * @since 3.15.0
 */
class ExternalAgentExecutorTest {

    private A2aClient a2aClient;

    private HttpJsonExternalCaller httpJsonCaller;

    private ExternalCredentialProvider credentialProvider;

    private ExternalContentSanitizer contentSanitizer;

    private ExternalAgentExecutor executor;

    @BeforeEach
    void setUp() {
        a2aClient = mock(A2aClient.class);
        httpJsonCaller = mock(HttpJsonExternalCaller.class);
        credentialProvider = mock(ExternalCredentialProvider.class);
        contentSanitizer = mock(ExternalContentSanitizer.class);
        executor = new ExternalAgentExecutor(a2aClient, httpJsonCaller);
        ReflectionTestUtils.setField(executor, "credentialProvider", credentialProvider);
        ReflectionTestUtils.setField(executor, "contentSanitizer", contentSanitizer);
        // 默认安检透传：只关心安检本身的用例再单独覆写
        Mockito.when(contentSanitizer.sanitize(Mockito.anyString(), Mockito.anyString()))
                .thenAnswer(invocation -> invocation.getArgument(0));
    }

    @Test
    void a2aProtocolDelegatesToA2aClient() throws Exception {
        when(credentialProvider.resolveApiKey(7L)).thenReturn("secret-key");
        when(a2aClient.sendMessageAndWait(anyString(), anyString(), any(), anyLong(), anyLong()))
                .thenReturn("远端产出");
        when(contentSanitizer.sanitize(anyString(), anyString())).thenReturn("远端产出");

        ExternalAgentOutcome outcome = executor.execute(a2aConfig(), "任务", null);

        assertThat(outcome.isSuccess()).isTrue();
        assertThat(outcome.getText()).isEqualTo("远端产出");
        verify(a2aClient).sendMessageAndWait(eq("https://peer.example.com/v1/a2a/agents/1"),
                eq("任务"), eq("secret-key"), eq(2000L), eq(60L));
    }

    @Test
    void httpJsonProtocolDelegatesToHttpCaller() throws Exception {
        ExternalAgentConfig config = new ExternalAgentConfig();
        config.setAgentId(8L);
        config.setProtocol(ExternalAgentConfig.PROTOCOL_HTTP_JSON);
        config.setEndpoint("https://api.example.com/v1/run");
        when(credentialProvider.resolveApiKey(8L)).thenReturn(null);
        when(httpJsonCaller.call(any(), anyString(), any(), any()))
                .thenReturn(successOutcome("HTTP 产出"));

        ExternalAgentOutcome outcome = executor.execute(config, "任务", "conv-1");

        assertThat(outcome.isSuccess()).isTrue();
        assertThat(outcome.getText()).isEqualTo("HTTP 产出");
        verify(httpJsonCaller).call(eq(config), eq("任务"), eq("conv-1"), eq((String) null));
        verify(a2aClient, never()).sendMessageAndWait(anyString(), anyString(), any(),
                anyLong(), anyLong());
    }

    @Test
    void credentialIsResolvedPerCallAndNeverCached() throws Exception {
        when(credentialProvider.resolveApiKey(7L)).thenReturn("k1", "k2");
        when(a2aClient.sendMessageAndWait(anyString(), anyString(), any(), anyLong(), anyLong()))
                .thenReturn("ok");

        executor.execute(a2aConfig(), "t1", null);
        executor.execute(a2aConfig(), "t2", null);

        // 现取现用：每次调用都重新解析，明文不缓存
        verify(credentialProvider, Mockito.times(2)).resolveApiKey(7L);
    }

    @Test
    void externalOutputIsScreenedBeforeUse() throws Exception {
        when(credentialProvider.resolveApiKey(7L)).thenReturn(null);
        when(a2aClient.sendMessageAndWait(anyString(), anyString(), any(), anyLong(), anyLong()))
                .thenReturn("原始远端内容");
        when(contentSanitizer.sanitize(anyString(), anyString())).thenReturn("安检后内容");

        ExternalAgentOutcome outcome = executor.execute(a2aConfig(), "任务", null);

        assertThat(outcome.getText()).isEqualTo("安检后内容");
        verify(contentSanitizer).sanitize("原始远端内容", "A2A:https://peer.example.com/v1/a2a/agents/1");
    }

    @Test
    void failedCallIsReportedWithoutThrowing() throws Exception {
        when(credentialProvider.resolveApiKey(7L)).thenReturn(null);
        when(a2aClient.sendMessageAndWait(anyString(), anyString(), any(), anyLong(), anyLong()))
                .thenThrow(new IllegalStateException("远端 500"));

        ExternalAgentOutcome outcome = executor.execute(a2aConfig(), "任务", null);

        assertThat(outcome.isSuccess()).isFalse();
        assertThat(outcome.getError()).contains("远端 500");
    }

    @Test
    void nestedCallIsRejectedByDepthLimit() throws Exception {
        when(credentialProvider.resolveApiKey(7L)).thenReturn(null);
        when(a2aClient.sendMessageAndWait(anyString(), anyString(), any(), anyLong(), anyLong()))
                .thenAnswer(invocation -> {
                    // 同线程再进一次 → 必须被深度上限拒绝
                    assertThatThrownBy(() -> executor.execute(a2aConfig(), "内层", null))
                            .isInstanceOf(BusinessException.class)
                            .hasMessageContaining("嵌套调用超过上限");
                    return "外层产出";
                });

        ExternalAgentOutcome outcome = executor.execute(a2aConfig(), "外层", null);

        assertThat(outcome.isSuccess()).isTrue();
        assertThat(outcome.getText()).isEqualTo("外层产出");
    }

    @Test
    void unsupportedProtocolIsRejected() {
        ExternalAgentConfig config = new ExternalAgentConfig();
        config.setProtocol("GRPC");

        assertThatThrownBy(() -> executor.execute(config, "任务", null))
                .isInstanceOf(BusinessException.class)
                .hasMessageContaining("不支持的外部协议");
    }

    @Test
    void missingProtocolIsRejected() {
        ExternalAgentConfig config = new ExternalAgentConfig();

        assertThatThrownBy(() -> executor.execute(config, "任务", null))
                .isInstanceOf(BusinessException.class)
                .hasMessageContaining("未配置协议");
    }

    private ExternalAgentConfig a2aConfig() {
        ExternalAgentConfig config = new ExternalAgentConfig();
        config.setAgentId(7L);
        config.setAgentName("外部助手");
        config.setProtocol(ExternalAgentConfig.PROTOCOL_A2A);
        config.setEndpoint("https://peer.example.com/v1/a2a/agents/1");
        config.setPollIntervalMs(2000L);
        config.setPollTimeoutSeconds(60L);
        return config;
    }

    private ExternalAgentOutcome successOutcome(String text) {
        ExternalAgentOutcome outcome = new ExternalAgentOutcome();
        outcome.setSuccess(true);
        outcome.setText(text);
        outcome.setDurationMs(12L);
        outcome.setHttpStatus(200);
        return outcome;
    }
}
