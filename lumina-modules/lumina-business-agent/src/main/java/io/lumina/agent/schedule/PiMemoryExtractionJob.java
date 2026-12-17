package io.lumina.agent.schedule;

import io.lumina.agent.infrastructure.entity.ConversationDO;
import io.lumina.agent.infrastructure.entity.MessageDO;
import io.lumina.agent.infrastructure.entity.PiRuntimeTurnDO;
import io.lumina.agent.infrastructure.mapper.ConversationMapper;
import io.lumina.agent.infrastructure.mapper.MessageMapper;
import io.lumina.agent.infrastructure.mapper.PiRuntimeTurnMapper;
import io.lumina.agent.service.ReflectiveMemoryService;
import io.lumina.common.core.BaseContext;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import java.util.Objects;
import java.util.UUID;

/** 消费 Pi 已提交的会话轮次，复用 Lumina 的长期记忆提取。 */
@Slf4j
@Component
@RequiredArgsConstructor
@ConditionalOnProperty(name = "lumina.agent.memory.reflective.enabled", havingValue = "true")
public class PiMemoryExtractionJob {
    private final PiRuntimeTurnMapper turnMapper;
    private final ConversationMapper conversationMapper;
    private final MessageMapper messageMapper;
    private final ReflectiveMemoryService reflectiveMemoryService;

    @Scheduled(fixedDelayString = "${lumina.pi-runtime.memory-poll-ms:15000}")
    public void extractPendingMemories() {
        for (PiRuntimeTurnDO turn : turnMapper.findPendingMemoryTurns()) {
            process(turn);
        }
    }

    private void process(PiRuntimeTurnDO turn) {
        var previous = BaseContext.current();
        String token = UUID.randomUUID().toString();
        try {
            BaseContext.setTenantId(turn.getTenantId());
            if (turnMapper.claimMemoryTurn(turn.getId(), turn.getTenantId(), token) == 0) {
                return;
            }
            boolean success = extract(turn);
            turnMapper.finishMemoryTurn(turn.getId(), turn.getTenantId(), token, success);
        } catch (RuntimeException e) {
            log.warn("Pi 长期记忆任务处理失败: turnId={}", turn.getId(), e);
        } finally {
            BaseContext.setCurrent(previous);
        }
    }

    private boolean extract(PiRuntimeTurnDO turn) {
        ConversationDO conversation = conversationMapper.selectById(turn.getConversationId());
        if (conversation == null || !Objects.equals(conversation.getTenantId(), turn.getTenantId())) {
            return true;
        }
        MessageDO message = messageMapper.selectById(turn.getMemoryMessageId());
        if (message == null || !Objects.equals(message.getConversationId(), conversation.getConversationId())
                || !"assistant".equals(message.getRole())) {
            return true;
        }
        BaseContext.setUserId(conversation.getUserId());
        return reflectiveMemoryService.tryExtractAndSave(conversation.getUserId(), conversation.getAgentId(),
                conversation.getConversationUuid(), turn.getUserMessage(), message.getContent());
    }
}
