package io.lumina.agent.service.impl;

import io.lumina.agent.infrastructure.entity.AgentDO;
import io.lumina.agent.infrastructure.mapper.AgentMapper;
import io.lumina.common.core.BaseContext;
import io.lumina.common.exception.BusinessException;
import io.lumina.common.util.CryptoUtil;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/**
 * {@link ExternalCredentialProviderImpl} 凭据供给单测
 *
 * <p>重点：跨租户取凭据必须被拒绝（租户隔离是凭据通道的安全底线）。
 *
 * @author Lumina Team
 * @since 3.15.0
 */
class ExternalCredentialProviderImplTest {

    private AgentMapper agentMapper;

    private ExternalCredentialProviderImpl provider;

    @BeforeEach
    void setUp() {
        agentMapper = mock(AgentMapper.class);
        provider = new ExternalCredentialProviderImpl(agentMapper);
        BaseContext.setTenantId(1L);
    }

    @AfterEach
    void tearDown() {
        BaseContext.clear();
    }

    @Test
    void decryptsStoredCredential() {
        AgentDO agentDO = new AgentDO();
        agentDO.setAgentId(7L);
        agentDO.setTenantId(1L);
        agentDO.setApiKeyEnc(CryptoUtil.encrypt("secret-key"));
        when(agentMapper.selectById(7L)).thenReturn(agentDO);

        assertThat(provider.resolveApiKey(7L)).isEqualTo("secret-key");
    }

    @Test
    void returnsNullWhenNoCredentialConfigured() {
        AgentDO agentDO = new AgentDO();
        agentDO.setAgentId(7L);
        agentDO.setTenantId(1L);
        when(agentMapper.selectById(7L)).thenReturn(agentDO);

        assertThat(provider.resolveApiKey(7L)).isNull();
    }

    @Test
    void crossTenantAgentIsRejected() {
        AgentDO agentDO = new AgentDO();
        agentDO.setAgentId(7L);
        agentDO.setTenantId(2L);
        agentDO.setApiKeyEnc(CryptoUtil.encrypt("secret-key"));
        when(agentMapper.selectById(7L)).thenReturn(agentDO);

        assertThatThrownBy(() -> provider.resolveApiKey(7L))
                .isInstanceOf(BusinessException.class)
                .hasMessageContaining("不存在");
    }

    @Test
    void missingAgentIsRejected() {
        when(agentMapper.selectById(7L)).thenReturn(null);

        assertThatThrownBy(() -> provider.resolveApiKey(7L))
                .isInstanceOf(BusinessException.class)
                .hasMessageContaining("不存在");
    }

    @Test
    void nullAgentIdReturnsNull() {
        assertThat(provider.resolveApiKey(null)).isNull();
    }
}
