package io.lumina.agent.service.impl;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import io.lumina.agent.api.dto.ToolCatalogConfigDTO;
import io.lumina.agent.infrastructure.entity.ToolCatalogDO;
import io.lumina.agent.infrastructure.mapper.ToolCatalogMapper;
import io.lumina.agent.service.ToolCatalogService;
import io.lumina.common.core.BaseContext;
import io.lumina.common.core.ErrorCode;
import io.lumina.common.exception.BusinessException;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Objects;

@Service
@RequiredArgsConstructor
public class ToolCatalogServiceImpl implements ToolCatalogService {
    private final ToolCatalogMapper mapper;
    private final ObjectMapper objectMapper;

    @Override
    public List<ToolSummary> listEffective() {
        Long tenantId = BaseContext.getTenantId();
        if (tenantId == null) {
            throw new BusinessException(ErrorCode.UNAUTHORIZED);
        }
        var effective = new LinkedHashMap<String, ToolSummary>();
        for (ToolCatalogDO tool : mapper.findEffectiveCandidates(tenantId)) {
            effective.putIfAbsent(tool.getName(), new ToolSummary(
                    tool.getName(), tool.getLabel(), tool.getDescription(), tool.getCategory(), tool.getEnabled()));
        }
        return List.copyOf(effective.values());
    }

    @Override
    public List<ToolConfig> listGlobal() {
        requireGlobalAdmin();
        return mapper.findEffectiveCandidates(0L).stream()
                .map(tool -> new ToolConfig(tool.getName(), tool.getLabel(), tool.getDescription(),
                        tool.getCategory(), tool.getKind(),
                        readJson(tool.getParameters()), readJson(tool.getConfig()), tool.getEnabled()))
                .toList();
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public void saveGlobal(String name, ToolCatalogConfigDTO request) {
        requireGlobalAdmin();
        if (!request.parameters().isObject() || !"object".equals(request.parameters().path("type").asText())
                || !request.config().isObject()) {
            throw new BusinessException(ErrorCode.BAD_REQUEST, "参数须为对象类型的 JSON Schema，执行配置须为 JSON 对象");
        }
        JsonNode config = request.config();
        switch (request.kind()) {
            case "WORKFLOW" -> {
                JsonNode steps = config.path("steps");
                if (!steps.isArray() || steps.isEmpty() || steps.size() > 12) {
                    throw new BusinessException(ErrorCode.BAD_REQUEST, "工作流须配置 1 至 12 个步骤");
                }
                for (JsonNode step : steps) {
                    requireText(step, "prompt");
                    requireText(step, "output");
                }
            }
            case "MCP", "FLOW", "KNOWLEDGE" -> {
                if (config.path("endpoint").asText().isBlank()) {
                    requireText(config, "endpointEnv");
                }
                if ("MCP".equals(request.kind())) {
                    requireText(config, "tool");
                } else if ("KNOWLEDGE".equals(request.kind())) {
                    requireText(config, "clientIdEnv");
                    requireText(config, "clientSecretEnv");
                    requireText(config, "userNameEnv");
                    if (!config.path("kbIds").isArray() || (request.enabled() && config.path("kbIds").isEmpty())) {
                        throw new BusinessException(ErrorCode.BAD_REQUEST, "启用智眸知识库须配置知识库 ID");
                    }
                    for (JsonNode id : config.path("kbIds")) {
                        if (!id.isIntegralNumber() || !id.canConvertToLong() || id.asLong() <= 0
                                || id.asLong() > 9_007_199_254_740_991L) {
                            throw new BusinessException(ErrorCode.BAD_REQUEST, "知识库 ID 须为正整数");
                        }
                    }
                } else if (!config.path("flows").isObject() || config.path("flows").isEmpty()) {
                    throw new BusinessException(ErrorCode.BAD_REQUEST, "金融数据源须配置流程映射");
                }
            }
            default -> throw new BusinessException(ErrorCode.BAD_REQUEST);
        }
        var tool = new ToolCatalogDO();
        tool.setName(name);
        tool.setLabel(request.label());
        tool.setDescription(request.description());
        tool.setCategory(request.category());
        tool.setKind(request.kind());
        tool.setParameters(request.parameters().toString());
        tool.setConfig(config.toString());
        tool.setEnabled(request.enabled());
        mapper.saveGlobal(tool);
    }

    private static void requireText(JsonNode node, String key) {
        if (!node.path(key).isTextual() || node.path(key).asText().isBlank()) {
            throw new BusinessException(ErrorCode.BAD_REQUEST, "缺少工具配置项 " + key);
        }
    }

    private static void requireGlobalAdmin() {
        String[] roles = BaseContext.getRoles();
        if (BaseContext.getUserId() == null || !Objects.equals(BaseContext.getTenantId(), 0L)
                || roles == null || !Arrays.asList(roles).contains("SUPER_ADMIN")) {
            throw new BusinessException(ErrorCode.FORBIDDEN);
        }
    }

    private JsonNode readJson(String value) {
        try {
            return objectMapper.readTree(value);
        } catch (JsonProcessingException exception) {
            throw new IllegalStateException("无效的工具配置", exception);
        }
    }
}
