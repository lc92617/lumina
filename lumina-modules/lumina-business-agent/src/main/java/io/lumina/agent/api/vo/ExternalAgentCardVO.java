package io.lumina.agent.api.vo;

import lombok.Data;

import java.io.Serializable;
import java.util.List;

/**
 * 外部 Agent 能力卡片 VO
 *
 * <p>远端 Agent 的能力声明（发现动作的结果）。内容来自远端，已过出口安检。
 *
 * @author Lumina Team
 * @since 3.15.0
 */
@Data
public class ExternalAgentCardVO implements Serializable {

    private static final long serialVersionUID = 1L;

    /** Agent 名称 */
    private String name;

    /** Agent 描述 */
    private String description;

    /** 远端 JSON-RPC 端点 */
    private String url;

    /** 技能声明 */
    private List<Skill> skills;

    /**
     * 技能声明
     */
    @Data
    public static class Skill implements Serializable {

        private static final long serialVersionUID = 1L;

        /** 技能名称 */
        private String name;

        /** 技能描述 */
        private String description;
    }
}
