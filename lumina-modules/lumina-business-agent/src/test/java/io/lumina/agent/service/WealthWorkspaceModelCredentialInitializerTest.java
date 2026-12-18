package io.lumina.agent.service;

import io.lumina.agent.infrastructure.mapper.AgentMapper;
import io.lumina.common.util.CryptoUtil;
import org.junit.jupiter.api.Test;
import org.springframework.test.util.ReflectionTestUtils;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class WealthWorkspaceModelCredentialInitializerTest {

    @Test
    void storesEncryptedCredentialAndStopsAfterImport() {
        AgentMapper mapper = mock(AgentMapper.class);
        var initializer = new WealthWorkspaceModelCredentialInitializer(mapper);
        ReflectionTestUtils.setField(initializer, "initialApiKey", "test-initial-api-key");
        when(mapper.initializeWorkspaceCredential(anyString())).thenAnswer(invocation -> {
            String ciphertext = invocation.getArgument(0);
            assertThat(ciphertext).doesNotContain("test-initial-api-key");
            assertThat(CryptoUtil.decrypt(ciphertext)).isEqualTo("test-initial-api-key");
            return 1;
        });

        initializer.initializeCredential();
        initializer.initializeCredential();

        verify(mapper, times(1)).initializeWorkspaceCredential(anyString());
    }

    @Test
    void waitsForMigrationAndStopsWhenExistingCredentialIsFound() {
        AgentMapper mapper = mock(AgentMapper.class);
        var initializer = new WealthWorkspaceModelCredentialInitializer(mapper);
        ReflectionTestUtils.setField(initializer, "initialApiKey", "test-bootstrap-key");
        when(mapper.initializeWorkspaceCredential(anyString())).thenReturn(0);
        when(mapper.hasWorkspaceCredential()).thenReturn(false, true);

        initializer.initializeCredential();
        initializer.initializeCredential();
        initializer.initializeCredential();

        verify(mapper, times(2)).initializeWorkspaceCredential(anyString());
        verify(mapper, times(2)).hasWorkspaceCredential();
    }
}
