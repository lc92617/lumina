package io.lumina.agent.infrastructure.mapper;

import com.baomidou.mybatisplus.annotation.InterceptorIgnore;
import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import io.lumina.agent.infrastructure.entity.ToolCatalogDO;
import org.apache.ibatis.annotations.Insert;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import org.apache.ibatis.annotations.Select;

import java.util.List;

@Mapper
public interface ToolCatalogMapper extends BaseMapper<ToolCatalogDO> {
    @InterceptorIgnore(tenantLine = "true")
    @Select("""
            SELECT id, tenant_id, name, label, description, category, kind, parameters, config, enabled
            FROM lumina_tool_definition WHERE tenant_id IN (0, #{tenantId}) AND deleted = 0
            ORDER BY tenant_id DESC, id DESC
            """)
    List<ToolCatalogDO> findEffectiveCandidates(@Param("tenantId") long tenantId);

    @InterceptorIgnore(tenantLine = "true")
    @Insert("""
            INSERT INTO lumina_tool_definition
                (tenant_id, name, label, description, category, kind, parameters, config, enabled)
            VALUES (0, #{name}, #{label}, #{description}, #{category}, #{kind}, #{parameters}, #{config}, #{enabled})
            ON DUPLICATE KEY UPDATE label = #{label}, description = #{description},
                category = #{category}, kind = #{kind}, parameters = #{parameters}, config = #{config}, enabled = #{enabled}, deleted = 0
            """)
    void saveGlobal(ToolCatalogDO tool);
}
