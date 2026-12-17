package io.lumina.agent.schedule;

import io.lumina.agent.infrastructure.entity.ConversationDO;
import io.lumina.agent.infrastructure.entity.MessageDO;
import io.lumina.agent.infrastructure.entity.PiRuntimeTurnDO;
import io.lumina.agent.infrastructure.mapper.ConversationMapper;
import io.lumina.agent.infrastructure.mapper.MessageMapper;
import io.lumina.agent.infrastructure.mapper.PiRuntimeTurnMapper;
import io.lumina.agent.service.ReflectiveMemoryService;
import io.lumina.common.core.BaseContext;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.*;

class PiMemoryExtractionJobTest {
    private final PiRuntimeTurnMapper turns = mock(PiRuntimeTurnMapper.class);
    private final ConversationMapper conversations = mock(ConversationMapper.class);
    private final MessageMapper messages = mock(MessageMapper.class);
    private final ReflectiveMemoryService memory = mock(ReflectiveMemoryService.class);
    private final PiMemoryExtractionJob job = new PiMemoryExtractionJob(turns, conversations, messages, memory);

    @BeforeEach
    void prepareTurn() {
        PiRuntimeTurnDO turn = new PiRuntimeTurnDO();
        turn.setId(1L);
        turn.setTenantId(7L);
        turn.setConversationId(2L);
        turn.setMemoryMessageId(3L);
        turn.setUserMessage("用户问题");

        ConversationDO conversation = new ConversationDO();
        conversation.setConversationId(2L);
        conversation.setConversationUuid("conversation-1");
        conversation.setAgentId(16L);
        conversation.setTenantId(7L);
        conversation.setUserId(21L);
        MessageDO reply = new MessageDO();
        reply.setMessageId(3L);
        reply.setConversationId(2L);
        reply.setRole("assistant");
        reply.setContent("助手回答");

        when(turns.findPendingMemoryTurns()).thenReturn(List.of(turn));
        when(conversations.selectById(2L)).thenReturn(conversation);
        when(messages.selectById(3L)).thenReturn(reply);
    }

    @AfterEach
    void clearContext() {
        BaseContext.clear();
    }

    @Test
    void successfulExtractionUsesConversationIdentityAndReleasesClaim() {
        when(turns.claimMemoryTurn(eq(1L), eq(7L), anyString())).thenReturn(1);
        BaseContext.setTenantId(30L);
        when(memory.tryExtractAndSave(21L, 16L, "conversation-1", "用户问题", "助手回答")).thenAnswer(call -> {
            assertThat(BaseContext.getTenantId()).isEqualTo(7L);
            assertThat(BaseContext.getUserId()).isEqualTo(21L);
            return true;
        });

        job.extractPendingMemories();

        var claim = org.mockito.ArgumentCaptor.forClass(String.class);
        verify(turns).claimMemoryTurn(eq(1L), eq(7L), claim.capture());
        verify(turns).finishMemoryTurn(1L, 7L, claim.getValue(), true);
        assertThat(BaseContext.getTenantId()).isEqualTo(30L);
    }

    @Test
    void allowsRetryWhenExtractionFails() {
        when(turns.claimMemoryTurn(eq(1L), eq(7L), anyString())).thenReturn(1);
        job.extractPendingMemories();
        verify(turns).finishMemoryTurn(eq(1L), eq(7L), anyString(), eq(false));
    }

    @Test
    void skipsWorkClaimedByAnotherInstance() {
        job.extractPendingMemories();
        verifyNoInteractions(memory);
        verify(turns, never()).finishMemoryTurn(anyLong(), anyLong(), anyString(), anyBoolean());
    }
}
