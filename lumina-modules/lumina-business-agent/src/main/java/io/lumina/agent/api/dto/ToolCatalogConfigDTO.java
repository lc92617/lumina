package io.lumina.agent.api.dto;

import com.fasterxml.jackson.databind.JsonNode;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

public record ToolCatalogConfigDTO(
        @NotBlank @Size(max = 100) String label,
        @NotBlank @Size(max = 500) String description,
        @NotBlank @Pattern(regexp = "[a-zA-Z0-9_.-]{1,64}") String category,
        @NotBlank @Pattern(regexp = "WORKFLOW|MCP|FLOW|KNOWLEDGE") String kind,
        @NotNull JsonNode parameters,
        @NotNull JsonNode config,
        @NotNull Boolean enabled
) {
}
