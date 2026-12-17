package io.lumina.agent.infrastructure.mapper;

import com.baomidou.mybatisplus.annotation.InterceptorIgnore;
import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import io.lumina.agent.infrastructure.entity.PiRuntimeTurnDO;
import org.apache.ibatis.annotations.Delete;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import org.apache.ibatis.annotations.Select;
import org.apache.ibatis.annotations.Update;

import java.util.List;

@Mapper
public interface PiRuntimeTurnMapper extends BaseMapper<PiRuntimeTurnDO> {
    @Delete("DELETE FROM lumina_pi_runtime_turn WHERE conversation_id = #{conversationId} AND tenant_id = #{tenantId}")
    void purgeConversation(@Param("conversationId") Long conversationId, @Param("tenantId") Long tenantId);

    /** 调度线程在取任务时扫描所有租户，其余操作按查询得到的租户归属执行。 */
    @InterceptorIgnore(tenantLine = "true")
    @Select("""
            SELECT id, tenant_id, conversation_id, memory_message_id, user_message
            FROM lumina_pi_runtime_turn
            WHERE deleted = 0 AND memory_ready_at <= CURRENT_TIMESTAMP
            ORDER BY memory_ready_at, id LIMIT 20
            """)
    List<PiRuntimeTurnDO> findPendingMemoryTurns();

    @Update("""
            UPDATE lumina_pi_runtime_turn
            SET memory_claim_token = #{token}, memory_ready_at = DATE_ADD(CURRENT_TIMESTAMP, INTERVAL 15 MINUTE)
            WHERE id = #{id} AND tenant_id = #{tenantId} AND deleted = 0 AND memory_ready_at <= CURRENT_TIMESTAMP
            """)
    int claimMemoryTurn(@Param("id") Long id, @Param("tenantId") Long tenantId, @Param("token") String token);

    @Update("""
            UPDATE lumina_pi_runtime_turn
            SET memory_claim_token = NULL,
                memory_ready_at = CASE WHEN #{success} THEN NULL ELSE DATE_ADD(CURRENT_TIMESTAMP, INTERVAL 1 MINUTE) END
            WHERE id = #{id} AND tenant_id = #{tenantId} AND memory_claim_token = #{token} AND deleted = 0
            """)
    void finishMemoryTurn(@Param("id") Long id, @Param("tenantId") Long tenantId,
                          @Param("token") String token, @Param("success") boolean success);
}
