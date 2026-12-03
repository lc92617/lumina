package io.lumina.agent.engine.impl;

import io.lumina.agent.config.LuminaAgentProperties;
import io.lumina.agent.config.RagProperties;
import io.lumina.agent.external.ExternalAgentConfig;
import io.lumina.agent.external.ExternalAgentExecutor;
import io.lumina.agent.external.ExternalAgentOutcome;
import io.lumina.agent.loader.ConfigLoader;
import io.lumina.agent.loader.PromptLoader;
import io.lumina.agent.manager.EnhancedToolManager;
import io.lumina.agent.manager.MemoryManager;
import io.lumina.agent.model.AgentConfig;
import io.lumina.agent.model.ChatModelFactory;
import io.lumina.agent.model.ExecuteResult;
import io.lumina.agent.model.StreamChunk;
import io.lumina.agent.monitor.ToolCircuitBreaker;
import io.lumina.agent.monitor.ToolInvocationRecorder;
import io.lumina.agent.resilience.LlmResilienceWrapper;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.Mockito;
import org.springframework.context.ApplicationContext;
import org.springframework.test.util.ReflectionTestUtils;

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;

/**
 * 外部 Agent 执行路径单测
 *
 * <p>核心性质：外部 Agent 没有 LLM——不得加载 Prompt、不得做模型路由、不得消耗
 * Token，产出直接作为执行结果返回。
 *
 * @author Lumina Team
 * @since 3.15.0
 */
class DefaultAgentExecutionEngineExternalTest {

    private DefaultAgentExecutionEngine engine;

    private PromptLoader promptLoader;

    private MemoryManager memoryManager;

    private ExternalAgentExecutor externalAgentExecutor;

    @BeforeEach
    void setUp() {
        promptLoader = Mockito.mock(PromptLoader.class);
        memoryManager = Mockito.mock(MemoryManager.class);
        externalAgentExecutor = Mockito.mock(ExternalAgentExecutor.class);
        engine = new DefaultAgentExecutionEngine(
                Mockito.mock(ConfigLoader.class),
                promptLoader,
                memoryManager,
                new LuminaAgentProperties(),
                Mockito.mock(ChatModelFactory.class),
                Mockito.mock(LlmResilienceWrapper.class),
                Mockito.mock(ApplicationContext.class),
                Mockito.mock(EnhancedToolManager.class),
                Mockito.mock(ToolInvocationRecorder.class),
                Mockito.mock(ToolCircuitBreaker.class),
                new io.micrometer.core.instrument.simple.SimpleMeterRegistry(),
                Mockito.mock(io.agentscope.core.rag.Knowledge.class),
                Mockito.mock(RagProperties.class));
        ReflectionTestUtils.setField(engine, "externalAgentExecutor", externalAgentExecutor);
    }

    @Test
    void externalAgentBypassesPromptLoadingAndReportsZeroTokens() {
        Mockito.when(externalAgentExecutor.execute(any(), anyString(), any()))
                .thenReturn(successOutcome("远端回答"));

        ExecuteResult result = engine.executeSync("external", "任务", externalConfig(), null);

        assertThat(result.getSuccess()).isTrue();
        assertThat(result.getResult()).isEqualTo("远端回答");
        assertThat(result.getTokenUsage()).isNotNull();
        assertThat(result.getTokenUsage().getTotalTokens()).isZero();
        assertThat(result.getTokenUsage().getPromptTokens()).isZero();
        assertThat(result.getTokenUsage().getCompletionTokens()).isZero();
    }

    @Test
    void externalAgentNeverLoadsPromptOrRoutesModel() {
        Mockito.when(externalAgentExecutor.execute(any(), anyString(), any()))
                .thenReturn(successOutcome("远端回答"));

        engine.executeSync("external", "任务", externalConfig(), null);

        Mockito.verify(promptLoader, Mockito.never()).loadPrompt(anyString());
        Mockito.verify(promptLoader, Mockito.never()).fillTemplate(anyString(), anyString());
    }

    @Test
    void externalAgentResultIsStoredInConversationMemory() {
        Mockito.when(externalAgentExecutor.execute(any(), anyString(), any()))
                .thenReturn(successOutcome("远端回答"));

        engine.executeSync("external", "任务", externalConfig(), "conv-1");

        Mockito.verify(memoryManager).addMemory(eq("conv-1"), eq("user"), anyString());
        Mockito.verify(memoryManager).addMemory(eq("conv-1"), eq("assistant"), eq("远端回答"));
    }

    @Test
    void externalAgentFailureIsReportedAsFailedResult() {
        ExternalAgentOutcome failed = new ExternalAgentOutcome();
        failed.setSuccess(false);
        failed.setError("远端 500");
        Mockito.when(externalAgentExecutor.execute(any(), anyString(), any())).thenReturn(failed);

        ExecuteResult result = engine.executeSync("external", "任务", externalConfig(), null);

        assertThat(result.getSuccess()).isFalse();
        assertThat(result.getError()).contains("远端 500");
    }

    @Test
    void externalAgentStreamReturnsSingleFinalChunk() {
        Mockito.when(externalAgentExecutor.execute(any(), anyString(), any()))
                .thenReturn(successOutcome("流式远端回答"));

        List<StreamChunk> chunks = engine.executeStream("external", "任务", externalConfig(), null)
                .collectList().block();

        assertThat(chunks).isNotNull();
        assertThat(chunks).hasSize(1);
        assertThat(chunks.get(0).type()).isEqualTo("FINAL");
        assertThat(chunks.get(0).content()).isEqualTo("流式远端回答");
        assertThat(chunks.get(0).last()).isTrue();
    }

    private AgentConfig externalConfig() {
        ExternalAgentConfig externalConfig = new ExternalAgentConfig();
        externalConfig.setAgentId(7L);
        externalConfig.setProtocol(ExternalAgentConfig.PROTOCOL_A2A);
        externalConfig.setEndpoint("https://peer.example.com/v1/a2a/agents/1");

        AgentConfig config = new AgentConfig();
        config.setAgentId(7L);
        config.setAgentName("外部助手");
        config.setAgentType(ExternalAgentConfig.AGENT_TYPE);
        config.setExternalConfig(externalConfig);
        return config;
    }

    private ExternalAgentOutcome successOutcome(String text) {
        ExternalAgentOutcome outcome = new ExternalAgentOutcome();
        outcome.setSuccess(true);
        outcome.setText(text);
        outcome.setDurationMs(42L);
        return outcome;
    }
}
