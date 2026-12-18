package io.lumina.agent.infrastructure.mapper;

import com.baomidou.mybatisplus.annotation.InterceptorIgnore;
import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import io.lumina.agent.infrastructure.entity.PromptDO;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import org.apache.ibatis.annotations.Select;

import java.util.List;

/**
 * Prompt Mapper
 *
 * @author Lumina Team
 * @since 2.0.0
 */
@Mapper
public interface PromptMapper extends BaseMapper<PromptDO> {

    @InterceptorIgnore(tenantLine = "true")
    @Select("""
            SELECT DISTINCT name FROM lumina_prompt
            WHERE tenant_id IN (0, #{tenantId}) AND is_deleted = 0 AND status = 1 AND is_active = 1
            ORDER BY name
            """)
    List<String> listActiveNames(@Param("tenantId") Long tenantId);
}
