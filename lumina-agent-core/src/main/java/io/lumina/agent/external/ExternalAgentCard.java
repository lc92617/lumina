package io.lumina.agent.external;

import com.fasterxml.jackson.databind.JsonNode;
import io.lumina.agent.util.JsonUtils;
import lombok.Data;

import java.io.Serializable;
import java.util.List;

/**
 * 远端 Agent Card（能力声明）
 *
 * <p>对应 A2A 协议的 Agent Card：远端声明自己叫什么、能做什么。
 * 由"发现"动作拉取并缓存，供列表展示与委派前的能力确认。
 *
 * <p>卡片内容是<b>远端可控</b>的（提示注入源），展示与入库前须经
 * {@link io.lumina.agent.security.ExternalContentSanitizer} 安检。
 *
 * @author Lumina Team
 * @since 3.15.0
 */
@Data
public class ExternalAgentCard implements Serializable {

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

    /**
     * 从 external_config JSON 中解析已发现的远端卡片
     *
     * @param externalConfig external_config 列的 JSON
     * @return 已发现的卡片；未发现或解析失败时返回 null
     */
    public static ExternalAgentCard parseDiscoveredCard(String externalConfig) {
        if (externalConfig == null || externalConfig.isBlank()) {
            return null;
        }
        try {
            JsonNode root = JsonUtils.OBJECT_MAPPER.readTree(externalConfig);
            JsonNode card = root.get("discoveredCard");
            if (card == null || card.isNull()) {
                return null;
            }
            return JsonUtils.OBJECT_MAPPER.treeToValue(card, ExternalAgentCard.class);
        } catch (Exception e) {
            return null;
        }
    }
}
