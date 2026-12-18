package io.lumina.agent.service;

import com.fasterxml.jackson.databind.JsonNode;
import io.lumina.agent.api.dto.ToolCatalogConfigDTO;

import java.util.List;

public interface ToolCatalogService {
    List<ToolSummary> listEffective();

    List<ToolConfig> listGlobal();

    void saveGlobal(String name, ToolCatalogConfigDTO request);

    record ToolSummary(String name, String label, String description, String category, boolean enabled) {
    }

    record ToolConfig(String name, String label, String description, String category, String kind,
                      JsonNode parameters, JsonNode config, boolean enabled) {
    }
}
