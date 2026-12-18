package io.lumina.agent.infrastructure.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableLogic;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

@Data
@TableName("lumina_tool_definition")
public class ToolCatalogDO {
    @TableId(type = IdType.AUTO)
    private Long id;
    private Long tenantId;
    private String name;
    private String label;
    private String description;
    private String category;
    private String kind;
    private String parameters;
    private String config;
    private Boolean enabled;
    @TableLogic
    private Integer deleted;
}
