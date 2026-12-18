package io.lumina.agent.infrastructure.mapper;

import com.baomidou.mybatisplus.annotation.InterceptorIgnore;
import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import io.lumina.agent.infrastructure.entity.ConversationDO;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import org.apache.ibatis.annotations.Select;

/**
 * 会话 Mapper
 *
 * @author Lumina Team
 * @since 1.1.0
 */
@Mapper
public interface ConversationMapper extends BaseMapper<ConversationDO> {
    // 保留已有 Pi 会话的所有者限制，即使关联 Agent 被停用、删除或切换协议。
    String PI_CONVERSATION = """
            (EXISTS (SELECT 1 FROM lumina_pi_runtime_turn t
                WHERE t.conversation_id = lumina_conversation.conversation_id
                  AND t.tenant_id = lumina_conversation.tenant_id)
             OR EXISTS (SELECT 1 FROM lumina_agent a
                WHERE a.agent_id = lumina_conversation.agent_id
                  AND (a.tenant_id = lumina_conversation.tenant_id
                    OR (a.tenant_id = 0 AND a.runtime_key = 'wealth-workbench'))
                  AND a.agent_type = 'External'
                  AND JSON_UNQUOTE(JSON_EXTRACT(IF(JSON_VALID(a.external_config), a.external_config, NULL),
                    '$.protocol')) = 'PI_RUNTIME'))
            """;

    @InterceptorIgnore(tenantLine = "true")
    @Select("""
            SELECT COUNT(*) > 0 FROM lumina_conversation
            WHERE conversation_id = #{conversationId} AND tenant_id = #{tenantId} AND deleted = 0 AND
            """ + PI_CONVERSATION)
    boolean isPiConversation(@Param("conversationId") Long conversationId, @Param("tenantId") Long tenantId);

}
