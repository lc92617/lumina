package io.lumina.agent.infrastructure.mapper;

import com.baomidou.mybatisplus.annotation.InterceptorIgnore;
import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import io.lumina.agent.infrastructure.entity.AgentDO;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import org.apache.ibatis.annotations.Select;
import org.apache.ibatis.annotations.Update;

/**
 * Agent Mapper
 *
 * @author Lumina Team
 * @since 1.0.0
 */
@Mapper
public interface AgentMapper extends BaseMapper<AgentDO> {

    @InterceptorIgnore(tenantLine = "true")
    @Update("""
            UPDATE lumina_agent SET api_key_enc = #{encryptedKey}
            WHERE tenant_id = 0 AND runtime_key = 'wealth-workbench' AND deleted = 0
              AND (api_key_enc IS NULL OR api_key_enc = '')
            """)
    int initializeWorkspaceCredential(@Param("encryptedKey") String encryptedKey);

    @InterceptorIgnore(tenantLine = "true")
    @Select("""
            SELECT EXISTS (SELECT 1 FROM lumina_agent
                WHERE tenant_id = 0 AND runtime_key = 'wealth-workbench' AND deleted = 0
                  AND api_key_enc IS NOT NULL AND api_key_enc <> '')
            """)
    boolean hasWorkspaceCredential();
}
